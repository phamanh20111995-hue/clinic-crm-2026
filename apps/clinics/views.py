from rest_framework import generics
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from apps.quyen.services import can
from .models import Room, Floor, Machine
from .serializers import RoomSerializer, RoomWriteSerializer, FloorSerializer, MachineSerializer


class ReadOrManageBranches(BasePermission):
    message = 'Bạn không có quyền sửa cơ sở, phòng, máy.'

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or can(request.user, 'branches.manage')


class RoomListView(generics.ListAPIView):
    """GET /api/rooms/ — so do phong Le tan (chi active + lich dang dien ra)."""
    serializer_class = RoomSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Room.objects.select_related('clinic').filter(is_active=True)
        p = self.request.query_params
        if p.get('clinic_id'): qs = qs.filter(clinic_id=p['clinic_id'])
        if p.get('room_type'): qs = qs.filter(room_type=p['room_type'])
        return qs.order_by('clinic', 'name')


class RoomManageView(generics.ListCreateAPIView):
    """GET /api/rooms/manage/ — tat ca phong (ke ca ngung) de quan ly. POST — them phong."""
    serializer_class = RoomWriteSerializer
    permission_classes = [IsAuthenticated, ReadOrManageBranches]

    def get_queryset(self):
        qs = Room.objects.all()
        p = self.request.query_params
        if p.get('clinic_id'): qs = qs.filter(clinic_id=p['clinic_id'])
        if p.get('floor_id'): qs = qs.filter(floor_id=p['floor_id'])
        return qs.order_by('floor__order', 'name')


class RoomDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH /api/rooms/manage/{id}/ — sua phong."""
    queryset = Room.objects.all()
    serializer_class = RoomWriteSerializer
    permission_classes = [IsAuthenticated, ReadOrManageBranches]


class FloorListCreateView(generics.ListCreateAPIView):
    """GET/POST /api/rooms/floors/ — tang theo co so (?clinic_id=)."""
    serializer_class = FloorSerializer
    permission_classes = [IsAuthenticated, ReadOrManageBranches]

    def get_queryset(self):
        qs = Floor.objects.all()
        cid = self.request.query_params.get('clinic_id')
        if cid: qs = qs.filter(clinic_id=cid)
        return qs.order_by('order', 'id')


class FloorDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH /api/rooms/floors/{id}/ — sua tang."""
    queryset = Floor.objects.all()
    serializer_class = FloorSerializer
    permission_classes = [IsAuthenticated, ReadOrManageBranches]


class MachineListCreateView(generics.ListCreateAPIView):
    """GET/POST /api/rooms/machines/ — may theo phong (?room_id=) hoac co so (?clinic_id=)."""
    serializer_class = MachineSerializer
    permission_classes = [IsAuthenticated, ReadOrManageBranches]

    def get_queryset(self):
        qs = Machine.objects.all()
        p = self.request.query_params
        if p.get('room_id'): qs = qs.filter(room_id=p['room_id'])
        if p.get('clinic_id'): qs = qs.filter(room__clinic_id=p['clinic_id'])
        return qs.order_by('name')


class MachineDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH /api/rooms/machines/{id}/ — sua may."""
    queryset = Machine.objects.all()
    serializer_class = MachineSerializer
    permission_classes = [IsAuthenticated, ReadOrManageBranches]
