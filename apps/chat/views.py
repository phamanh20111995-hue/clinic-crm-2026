from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.utils import timezone
from datetime import timedelta

from apps.quyen.services import can
from .models import ChatChannel, Message, Notification
from .serializers import (
    ChatChannelSerializer, ChatChannelCreateSerializer,
    MessageSerializer, MessageCreateSerializer, NotificationSerializer,
    MemberSerializer,
)


class ChannelListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return ChatChannel.objects.filter(members=self.request.user).prefetch_related('members', 'messages')

    def get_serializer_class(self):
        return ChatChannelCreateSerializer if self.request.method == 'POST' else ChatChannelSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        channel = serializer.save()
        return Response(ChatChannelSerializer(channel, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)


class ChannelDetailView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ChatChannelSerializer

    def get_queryset(self):
        return ChatChannel.objects.filter(members=self.request.user)


class MessageListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]

    def get_channel(self):
        channel = get_object_or_404(ChatChannel, pk=self.kwargs['channel_id'], members=self.request.user)
        return channel

    def get_queryset(self):
        channel = self.get_channel()
        return Message.objects.filter(channel=channel).select_related('sender').order_by('created_at')

    def get_serializer_class(self):
        return MessageCreateSerializer if self.request.method == 'POST' else MessageSerializer

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        ctx['channel'] = self.get_channel()
        return ctx

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        msg = serializer.save()
        channel = self.get_channel()
        sender_name = request.user.get_full_name() or request.user.email
        if msg.message_type == 'text':
            body = msg.content[:50] + ('…' if len(msg.content) > 50 else '')
        elif msg.message_type == 'image':
            body = '[Hình ảnh]'
        elif msg.message_type == 'video':
            body = '[Video]'
        else:
            body = '[Tệp đính kèm]'
        recipients = channel.members.exclude(pk=request.user.pk)
        Notification.objects.bulk_create([
            Notification(
                recipient=member,
                notif_type='general',
                title=f'Tin nhắn mới từ {sender_name}',
                body=body,
                data={'channel_id': channel.id, 'message_id': msg.id, 'kind': 'message_new'},
            ) for member in recipients
        ])
        return Response(MessageSerializer(msg, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def pin_message(request, message_id):
    msg = get_object_or_404(Message, pk=message_id, channel__members=request.user)
    msg.is_pinned = not msg.is_pinned
    msg.save(update_fields=['is_pinned'])
    return Response({'is_pinned': msg.is_pinned})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def edit_message(request, message_id):
    msg = get_object_or_404(Message, pk=message_id, channel__members=request.user)
    if msg.sender != request.user:
        return Response({'detail': 'Chỉ người gửi mới được sửa tin nhắn.'}, status=status.HTTP_403_FORBIDDEN)
    if (timezone.now() - msg.created_at) > timedelta(hours=1):
        return Response({'detail': 'Đã quá thời gian cho phép (1 giờ).'}, status=status.HTTP_403_FORBIDDEN)
    if msg.message_type != 'text':
        return Response({'detail': 'Chỉ sửa được tin nhắn text.'}, status=status.HTTP_400_BAD_REQUEST)
    if msg.is_recalled:
        return Response({'detail': 'Tin nhắn đã thu hồi, không sửa được.'}, status=status.HTTP_400_BAD_REQUEST)
    content = request.data.get('content', '').strip()
    if not content:
        return Response({'detail': 'Nội dung không được để trống.'}, status=status.HTTP_400_BAD_REQUEST)
    msg.content = content
    msg.is_edited = True
    msg.save(update_fields=['content', 'is_edited'])
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)(f'chat_{msg.channel_id}', {
            'type': 'chat_message_edited',
            'message_id': msg.id,
            'content': msg.content,
            'is_edited': True,
        })
    return Response(MessageSerializer(msg, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def recall_message(request, message_id):
    msg = get_object_or_404(Message, pk=message_id, channel__members=request.user)
    if msg.sender != request.user:
        return Response({'detail': 'Chỉ người gửi mới được thu hồi tin nhắn.'}, status=status.HTTP_403_FORBIDDEN)
    if (timezone.now() - msg.created_at) > timedelta(hours=1):
        return Response({'detail': 'Đã quá thời gian cho phép (1 giờ).'}, status=status.HTTP_403_FORBIDDEN)
    if msg.is_recalled:
        return Response({'detail': 'Tin nhắn đã thu hồi rồi.'}, status=status.HTTP_400_BAD_REQUEST)
    msg.is_recalled = True
    msg.save(update_fields=['is_recalled'])
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)(f'chat_{msg.channel_id}', {
            'type': 'chat_message_recalled',
            'message_id': msg.id,
        })
    return Response(MessageSerializer(msg, context={'request': request}).data)


class NotificationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user)
        unread_only = self.request.query_params.get('unread')
        if unread_only == '1':
            qs = qs.filter(is_read=False)
        return qs


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_notification_read(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.is_read = True
    notif.save(update_fields=['is_read'])
    return Response({'status': 'ok'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_all_notifications_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return Response({'status': 'ok'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def get_or_create_direct(request):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user_id = request.data.get('user_id')
    if not user_id:
        return Response({'detail': 'Thiếu user_id.'}, status=status.HTTP_400_BAD_REQUEST)
    target = User.objects.filter(pk=user_id, is_active=True).first()
    if not target:
        return Response({'detail': 'Không tìm thấy user.'}, status=status.HTTP_404_NOT_FOUND)
    if target == request.user:
        return Response({'detail': 'Không thể chat với chính mình.'}, status=status.HTTP_400_BAD_REQUEST)

    from django.db.models import Count
    channel = (
        ChatChannel.objects
        .filter(channel_type='direct', members=request.user)
        .filter(members=target)
        .annotate(member_count=Count('members'))
        .filter(member_count=2)
        .first()
    )
    if not channel:
        channel = ChatChannel.objects.create(channel_type='direct', created_by=request.user)
        channel.members.set([request.user, target])

    return Response(ChatChannelSerializer(channel, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_members(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Chỉ thêm thành viên vào nhóm.'}, status=status.HTTP_400_BAD_REQUEST)
    is_owner = request.user == channel.created_by
    is_admin = channel.admins.filter(pk=request.user.pk).exists()
    if not is_owner and not is_admin and not can(request.user, 'chat.manage'):
        return Response({'detail': 'Không có quyền thêm thành viên.'}, status=status.HTTP_403_FORBIDDEN)

    from django.contrib.auth import get_user_model
    User = get_user_model()
    user_ids = request.data.get('user_ids', [])
    if not user_ids:
        return Response({'detail': 'Thiếu user_ids.'}, status=status.HTTP_400_BAD_REQUEST)
    new_users = User.objects.filter(pk__in=user_ids, is_active=True)
    channel.members.add(*new_users)
    return Response(ChatChannelSerializer(channel, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def leave_channel(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Không thể rời kênh trực tiếp.'}, status=status.HTTP_400_BAD_REQUEST)
    if request.user == channel.created_by:
        return Response({'detail': 'Trưởng nhóm phải chuyển quyền trước khi rời.'}, status=status.HTTP_400_BAD_REQUEST)
    channel.admins.remove(request.user)
    channel.members.remove(request.user)
    return Response({'detail': 'Đã rời nhóm.'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def remove_member(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Chỉ xóa thành viên khỏi nhóm.'}, status=status.HTTP_400_BAD_REQUEST)

    is_owner = request.user == channel.created_by
    is_admin = channel.admins.filter(pk=request.user.pk).exists()
    if not is_owner and not is_admin and not can(request.user, 'chat.manage'):
        return Response({'detail': 'Không có quyền xóa thành viên.'}, status=status.HTTP_403_FORBIDDEN)

    user_id = request.data.get('user_id')
    if not user_id:
        return Response({'detail': 'Thiếu user_id.'}, status=status.HTTP_400_BAD_REQUEST)
    if user_id == request.user.id:
        return Response({'detail': 'Dùng endpoint leave để tự rời.'}, status=status.HTTP_400_BAD_REQUEST)
    if channel.created_by_id and user_id == channel.created_by_id:
        return Response({'detail': 'Không thể xóa trưởng nhóm.'}, status=status.HTTP_400_BAD_REQUEST)
    target_is_admin = channel.admins.filter(pk=user_id).exists()
    if target_is_admin and not is_owner:
        return Response({'detail': 'Chỉ trưởng nhóm mới xóa được phó nhóm.'}, status=status.HTTP_403_FORBIDDEN)

    channel.admins.remove(user_id)
    channel.members.remove(user_id)
    return Response(ChatChannelSerializer(channel, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def disband_channel(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Không thể giải tán kênh trực tiếp.'}, status=status.HTTP_400_BAD_REQUEST)
    if request.user != channel.created_by and not can(request.user, 'chat.manage'):
        return Response({'detail': 'Chỉ trưởng nhóm mới giải tán được nhóm.'}, status=status.HTTP_403_FORBIDDEN)
    channel.delete()
    return Response({'detail': 'Đã giải tán nhóm.'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def promote_admin(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Chỉ áp dụng cho nhóm.'}, status=status.HTTP_400_BAD_REQUEST)
    if request.user != channel.created_by:
        return Response({'detail': 'Chỉ trưởng nhóm mới phong phó.'}, status=status.HTTP_403_FORBIDDEN)
    user_id = request.data.get('user_id')
    if not user_id:
        return Response({'detail': 'Thiếu user_id.'}, status=status.HTTP_400_BAD_REQUEST)
    if not channel.members.filter(pk=user_id).exists():
        return Response({'detail': 'User không phải thành viên.'}, status=status.HTTP_400_BAD_REQUEST)
    channel.admins.add(user_id)
    return Response(ChatChannelSerializer(channel, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def demote_admin(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Chỉ áp dụng cho nhóm.'}, status=status.HTTP_400_BAD_REQUEST)
    if request.user != channel.created_by:
        return Response({'detail': 'Chỉ trưởng nhóm mới hạ phó.'}, status=status.HTTP_403_FORBIDDEN)
    user_id = request.data.get('user_id')
    if not user_id:
        return Response({'detail': 'Thiếu user_id.'}, status=status.HTTP_400_BAD_REQUEST)
    channel.admins.remove(user_id)
    return Response(ChatChannelSerializer(channel, context={'request': request}).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def transfer_owner(request, pk):
    channel = get_object_or_404(ChatChannel, pk=pk, members=request.user)
    if channel.channel_type != 'group':
        return Response({'detail': 'Chỉ áp dụng cho nhóm.'}, status=status.HTTP_400_BAD_REQUEST)
    if request.user != channel.created_by:
        return Response({'detail': 'Chỉ trưởng nhóm mới chuyển quyền.'}, status=status.HTTP_403_FORBIDDEN)
    user_id = request.data.get('user_id')
    if not user_id:
        return Response({'detail': 'Thiếu user_id.'}, status=status.HTTP_400_BAD_REQUEST)
    if not channel.members.filter(pk=user_id).exists():
        return Response({'detail': 'User không phải thành viên.'}, status=status.HTTP_400_BAD_REQUEST)
    channel.admins.remove(user_id)
    channel.created_by_id = user_id
    channel.save(update_fields=['created_by'])
    return Response(ChatChannelSerializer(channel, context={'request': request}).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def chat_contacts(request):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    qs = User.objects.filter(is_active=True).exclude(pk=request.user.pk).order_by('first_name', 'email')
    return Response(MemberSerializer(qs, many=True).data)
