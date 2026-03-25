from django.contrib import admin
from .models import Pedido, NotaFiscal, Produto, EstoqueItem, ItemPedido, ItemNotaFiscal, Cliente, Perda

@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = ('nome', 'preco', 'ativo', 'ordem')
    list_editable = ('preco', 'ativo', 'ordem')
    list_filter = ('ativo',)
    prepopulated_fields = {'slug': ('nome',)}
    ordering = ('ordem', 'nome')


@admin.register(EstoqueItem)
class EstoqueItemAdmin(admin.ModelAdmin):
    list_display = ('produto', 'quantidade')
    list_editable = ('quantidade',)


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('apto', 'nome', 'telefone')
    search_fields = ('apto', 'nome')


class ItemPedidoInline(admin.TabularInline):
    model = ItemPedido
    extra = 1
    fields = ('produto', 'quantidade', 'preco_unitario')


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ('apartamento','data_hora_pedido','data_hora_entrega','pago','total_display')
    list_filter = ('pago',)
    ordering = ('-data_hora_pedido',)
    inlines = [ItemPedidoInline]
    
    def total_display(self, obj):
        return f"R$ {obj.total():.2f}"
    total_display.short_description = 'Total'


class ItemNotaFiscalInline(admin.TabularInline):
    model = ItemNotaFiscal
    extra = 7  # Um para cada produto
    fields = ('produto', 'custo_total', 'quantidade_produzida', 'custo_unitario_display')
    readonly_fields = ('custo_unitario_display',)
    
    def custo_unitario_display(self, obj):
        if obj.pk and obj.quantidade_produzida > 0:
            return f"R$ {obj.custo_unitario():.2f}"
        return "-"
    custo_unitario_display.short_description = 'Custo Unit.'


@admin.register(NotaFiscal)
class NotaFiscalAdmin(admin.ModelAdmin):
    list_display = ('data', 'descricao_curta', 'total_investido_display', 'data_cadastro')
    ordering = ('-data',)
    inlines = [ItemNotaFiscalInline]
    fields = ('data', 'descricao')
    
    def descricao_curta(self, obj):
        return obj.descricao[:50] if obj.descricao else "-"
    descricao_curta.short_description = 'Descrição'
    
    def total_investido_display(self, obj):
        return f"R$ {obj.total_investido():.2f}"
    total_investido_display.short_description = 'Total Investido'
    
    def save_formset(self, request, form, formset, change):
        """Ao salvar os itens da nota fiscal, atualizar estoque automaticamente"""
        instances = formset.save(commit=False)
        
        # Guardar as quantidades antigas antes de salvar (para calcular diferença)
        quantidades_antigas = {}
        for instance in instances:
            if instance.pk:  # Se já existe, guardar quantidade antiga
                try:
                    item_antigo = ItemNotaFiscal.objects.get(pk=instance.pk)
                    quantidades_antigas[instance.pk] = item_antigo.quantidade_produzida
                except ItemNotaFiscal.DoesNotExist:
                    quantidades_antigas[instance.pk] = 0
        
        # Salvar os itens
        for instance in instances:
            instance.save()
        formset.save_m2m()
        
        # Processar itens deletados (remover do estoque)
        for deleted_obj in formset.deleted_objects:
            if deleted_obj.quantidade_produzida > 0:
                estoque_item = EstoqueItem.objects.filter(produto=deleted_obj.produto).first()
                if estoque_item:
                    estoque_item.quantidade -= deleted_obj.quantidade_produzida
                    estoque_item.save()
                    self.message_user(request, f'✓ Estoque de {deleted_obj.produto.nome} ajustado: -{deleted_obj.quantidade_produzida} unidades (item removido)', level='warning')
        
        # Atualizar estoque baseado na diferença
        for item in instances:
            if item.quantidade_produzida > 0:
                estoque_item, created = EstoqueItem.objects.get_or_create(
                    produto=item.produto,
                    defaults={'quantidade': 0}
                )
                
                if item.pk in quantidades_antigas:
                    # Item editado - ajustar pela diferença
                    quantidade_antiga = quantidades_antigas[item.pk]
                    diferenca = item.quantidade_produzida - quantidade_antiga
                    
                    if diferenca != 0:
                        estoque_item.quantidade += diferenca
                        estoque_item.save()
                        
                        sinal = '+' if diferenca > 0 else ''
                        self.message_user(request, f'✓ Estoque de {item.produto.nome} ajustado: {sinal}{diferenca} unidades (de {quantidade_antiga} para {item.quantidade_produzida})', level='success')
                else:
                    # Item novo - adicionar ao estoque
                    estoque_item.quantidade += item.quantidade_produzida
                    estoque_item.save()
                    self.message_user(request, f'✓ Estoque de {item.produto.nome} atualizado: +{item.quantidade_produzida} unidades', level='success')
    
    class Media:
        css = {
            'all': ('admin/css/custom_admin.css',)
        }
    
    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        # Adicionar texto de ajuda
        if 'descricao' in form.base_fields:
            form.base_fields['descricao'].help_text = (
                '💡 <strong>Importante:</strong> Para Carne e Carne c/ Legume, use a mesma carne! '
                'Divida o custo total da carne proporcionalmente entre as quantidades produzidas.<br>'
                '<strong>Exemplo:</strong> Se gastou R$280 e fez 20 carnes + 10 c/legume = 30 espetos total.<br>'
                '• Carne: R$186,67 (custo: 280/30*20) para 20 unidades<br>'
                '• Carne c/ Legume: R$93,33 (custo: 280/30*10) para 10 unidades<br><br>'
                '<strong>🎯 Estoque:</strong> Ao salvar, o estoque será atualizado automaticamente!<br>'
                '• Carne: +20 unidades no estoque de Carne<br>'
                '• Carne c/ Legume: +10 unidades no estoque de Carne c/ Legume'
            )
        return form


@admin.register(Perda)
class PerdaAdmin(admin.ModelAdmin):
    list_display = ('data', 'produto', 'quantidade', 'motivo')
    list_filter = ('produto', 'data')
    ordering = ('-data',)
    date_hierarchy = 'data'
    
    def save_model(self, request, obj, form, change):
        """Ao registrar uma perda, descontar do estoque"""
        # Primeiro salvar o objeto
        super().save_model(request, obj, form, change)
        
        # Se não está editando (é nova), atualizar estoque
        if not change:
            estoque_item = EstoqueItem.objects.filter(produto=obj.produto).first()
            if estoque_item:
                estoque_item.quantidade -= obj.quantidade
                estoque_item.save()
                self.message_user(
                    request, 
                    f'✓ Perda registrada e estoque atualizado: -{obj.quantidade} {obj.produto.nome}',
                    level='success'
                )
            else:
                self.message_user(
                    request,
                    f'⚠ Perda registrada, mas produto não tem estoque cadastrado.',
                    level='warning'
                )
