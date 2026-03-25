from django.urls import path
from . import views
urlpatterns = [
    path('', views.pedidos_pendentes, name='pendentes'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard-completo/', views.dashboard_completo, name='dashboard_completo'),
    path('dashboard-apartamentos/', views.dashboard_apartamentos, name='dashboard_apartamentos'),
    path('dashboard-produtos/', views.dashboard_produtos, name='dashboard_produtos'),
    path('dashboard-dias-semana/', views.dashboard_dias_semana, name='dashboard_dias_semana'),
    path('dashboard-evolucao/', views.dashboard_evolucao, name='dashboard_evolucao'),
    path('dashboard-estoque/', views.dashboard_estoque, name='dashboard_estoque'),
    path('dashboard-blocos/', views.dashboard_blocos, name='dashboard_blocos'),
    path('entregues/', views.pedidos_entregues, name='entregues'),
    path('novo/', views.novo_pedido, name='novo_pedido'),
    path('aguardar/<int:pedido_id>/', views.marcar_aguardando, name='aguardar'),
    path('aguardando/', views.pedidos_aguardando, name='aguardando'),
    path('entregar/<int:pedido_id>/', views.marcar_entregue, name='entregar'),
    path('pago/<int:pedido_id>/', views.marcar_pago, name='pago'),
    path('editar/<int:pedido_id>/', views.editar_pedido, name='editar_pedido'),
    path('deletar/<int:pedido_id>/', views.deletar_pedido, name='deletar_pedido'),
    # path('estoque/', views.gerenciar_estoque, name='gerenciar_estoque'),  # Removido - use o Admin
    path('relatorio/', views.relatorio_diario, name='relatorio'),
    # path('precos/', views.gerenciar_precos, name='gerenciar_precos'),  # Removido - use o Admin
    path('custos/', views.analise_custos, name='analise_custos'),
]
