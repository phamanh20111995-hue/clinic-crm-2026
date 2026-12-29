from django.urls import path

from . import don

urlpatterns = [
    path('mine/', don.mine_view),
    path('todo/', don.todo_view),
    path('done/', don.done_view),
    path('count/', don.count_view),
]
