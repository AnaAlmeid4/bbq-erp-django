from django.db import models
from django.utils import timezone

class OpcaoExtra(models.TextChoices):
    MOLO_ALHO = 'alho', 'Molho Alho'
    MOLHO_VERMELHO = 'vermelho', 'Molho Vermelho'
    SALADA_REPOLHO = 'salada', 'Saladinha de Repolho'

class Produto(models.Model):
    """Modelo para gerenciar produtos vendidos de forma configurável"""
    nome = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)  # Ex: kafta, frango, carne
    preco = models.DecimalField(max_digits=5, decimal_places=2, default=10.00)
    ativo = models.BooleanField(default=True)
    ordem = models.IntegerField(default=0)  # Para controlar ordem de exibição
    
    class Meta:
        ordering = ['ordem', 'nome']
        verbose_name = 'Produto'
        verbose_name_plural = 'Produtos'
    
    def __str__(self):
        return self.nome


class EstoqueItem(models.Model):
    """Estoque de produtos - agora dinâmico"""
    produto = models.OneToOneField(Produto, on_delete=models.CASCADE, related_name='estoque')
    quantidade = models.IntegerField(default=0)
    
    class Meta:
        verbose_name = 'Estoque'
        verbose_name_plural = 'Estoques'

    def __str__(self):
        return f"Estoque de {self.produto.nome}: {self.quantidade}"


class Estoque(models.Model):
    """Modelo antigo de estoque - mantido para compatibilidade"""
    carne = models.IntegerField(default=30)
    carne_legume = models.IntegerField(default=30)
    queijinho = models.IntegerField(default=14)
    linguica = models.IntegerField(default=18)
    frango = models.IntegerField(default=20)

    def __str__(self):
        return "Estoque Atual (Legado)"
    
class Cliente(models.Model):
    apto = models.CharField(max_length=20, unique=True)
    nome = models.CharField(max_length=100)
    telefone = models.CharField(max_length=20, blank=True, null=True)

    def __str__(self):
        return f"{self.apto} - {self.nome}"

class Pedido(models.Model):
    apartamento = models.CharField(max_length=10)
    cliente = models.ForeignKey(
        "Cliente",
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    celular = models.CharField(max_length=20, blank=True, null=True)  # <-- ADD AQUI
    aguardando = models.BooleanField(default=False)
    data_hora_pedido = models.DateTimeField(auto_now_add=True)
    data_hora_entrega = models.DateTimeField(null=True, blank=True)
    pago = models.BooleanField(default=False)
    carne = models.PositiveIntegerField(default=0)
    carne_legume = models.PositiveIntegerField(default=0)
    queijinho = models.PositiveIntegerField(default=0)
    linguica = models.PositiveIntegerField(default=0)
    frango = models.PositiveIntegerField(default=0)
    extra1 = models.CharField(max_length=20, choices=OpcaoExtra.choices, null=True, blank=True)
    extra2 = models.CharField(max_length=20, choices=OpcaoExtra.choices, null=True, blank=True)
    
    def total(self):
        """Calcula o total do pedido usando ItemPedido"""
        total_itens = sum(item.subtotal() for item in self.itens.all())
        
        # Fallback para campos antigos se não houver itens
        if total_itens == 0:
            preco = Preco.objects.first()
            if not preco:
                preco = Preco.objects.create()
            total_antigo = (
                self.carne * preco.carne +
                self.carne_legume * preco.carne_legume +
                self.queijinho * preco.queijinho +
                self.linguica * preco.linguica +
                self.frango * preco.frango
            )
            return total_antigo
        
        return total_itens

    def marcar_entregue(self):
        self.data_hora_entrega = timezone.now()
        self.save()
    def __str__(self):
        return f"Pedido Apto {self.apartamento} - {self.data_hora_pedido.strftime('%d/%m %H:%M')}"


class ItemPedido(models.Model):
    """Itens do pedido - relação dinâmica entre Pedido e Produto"""
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name='itens')
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    quantidade = models.PositiveIntegerField(default=1)
    preco_unitario = models.DecimalField(max_digits=5, decimal_places=2)  # Congela o preço no momento do pedido
    
    class Meta:
        verbose_name = 'Item do Pedido'
        verbose_name_plural = 'Itens do Pedido'
    
    def subtotal(self):
        return self.quantidade * self.preco_unitario
    
    def __str__(self):
        return f"{self.quantidade}x {self.produto.nome}"


class Preco(models.Model):
    carne = models.DecimalField(max_digits=5, decimal_places=2, default=10)
    carne_legume = models.DecimalField(max_digits=5, decimal_places=2, default=10)
    queijinho = models.DecimalField(max_digits=5, decimal_places=2, default=9)
    linguica = models.DecimalField(max_digits=5, decimal_places=2, default=9)
    frango = models.DecimalField(max_digits=5, decimal_places=2, default=9)

    class Meta:
        verbose_name = 'Tabela de Preços (Legado)'
        verbose_name_plural = 'Tabelas de Preços (Legado)'

    def __str__(self):
        return "Tabela de Preços (Legado)"
    
    def get_preco():
        preco, created = Preco.objects.get_or_create(id=1)
        return preco


class NotaFiscal(models.Model):
    data = models.DateField()  # Data que você escolhe (geralmente do dia de venda)
    descricao = models.CharField(max_length=200, blank=True, null=True)
    
    # Valores gastos em cada item
    custo_carne = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    custo_carne_legume = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    custo_queijinho = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    custo_linguica = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    custo_frango = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    
    # Quantidades que PRODUZIU (montou os espetos)
    qtd_carne = models.IntegerField(default=0)
    qtd_carne_legume = models.IntegerField(default=0)
    qtd_queijinho = models.IntegerField(default=0)
    qtd_linguica = models.IntegerField(default=0)
    qtd_frango = models.IntegerField(default=0)
    
    data_cadastro = models.DateTimeField(auto_now_add=True)
    
    def custo_unitario_carne(self):
        # Custo da carne é dividido entre carne normal e carne com legume
        total_espetos = self.qtd_carne + self.qtd_carne_legume
        return self.custo_carne / total_espetos if total_espetos > 0 else 0
    
    def custo_unitario_carne_legume(self):
        # Mesmo custo que a carne, pois usam a mesma carne
        return self.custo_unitario_carne()
    
    def custo_unitario_queijinho(self):
        return self.custo_queijinho / self.qtd_queijinho if self.qtd_queijinho > 0 else 0
    
    def custo_unitario_linguica(self):
        return self.custo_linguica / self.qtd_linguica if self.qtd_linguica > 0 else 0
    
    def custo_unitario_frango(self):
        return self.custo_frango / self.qtd_frango if self.qtd_frango > 0 else 0
    
    def total_investido(self):
        # Total dos campos antigos
        total_antigo = (
            self.custo_carne + self.custo_carne_legume + 
            self.custo_queijinho + self.custo_linguica + self.custo_frango
        )
        
        # Total dos novos itens
        total_novo = sum(item.custo_total for item in self.itens_nota.all())
        
        return total_antigo + total_novo
    
    def __str__(self):
        return f"Compra {self.data.strftime('%d/%m/%Y')} - R$ {self.total_investido():.2f}"
    
    class Meta:
        ordering = ['-data']
        verbose_name = 'Nota Fiscal'
        verbose_name_plural = 'Notas Fiscais'


class ItemNotaFiscal(models.Model):
    """Itens da nota fiscal - relação dinâmica"""
    nota = models.ForeignKey(NotaFiscal, on_delete=models.CASCADE, related_name='itens_nota')
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    custo_total = models.DecimalField(max_digits=8, decimal_places=2, help_text="Custo total gasto neste produto")
    quantidade_produzida = models.IntegerField(help_text="Quantidade de espetos produzidos")
    preco_custo_unitario = models.DecimalField(
        max_digits=8, 
        decimal_places=2, 
        null=True, 
        blank=True,
        help_text="Preço unitário da nota (congelado para histórico)"
    )
    
    class Meta:
        verbose_name = 'Item da Nota Fiscal'
        verbose_name_plural = 'Itens da Nota Fiscal'
    
    def custo_unitario(self):
        # Se foi congelado na nota, usar esse valor
        if self.preco_custo_unitario:
            return self.preco_custo_unitario
        # Caso contrário, calcular
        return self.custo_total / self.quantidade_produzida if self.quantidade_produzida > 0 else 0
    
    def __str__(self):
        return f"{self.produto.nome} - {self.quantidade_produzida} unidades"


class Perda(models.Model):
    """Registro de perdas/desperdícios de produtos"""
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT, related_name='perdas')
    quantidade = models.IntegerField(help_text="Quantidade perdida/desperdiçada")
    data = models.DateField(default=timezone.now)
    motivo = models.CharField(max_length=200, blank=True, help_text="Ex: vencido, estragado, quebrado")
    
    class Meta:
        ordering = ['-data']
        verbose_name = 'Perda/Desperdício'
        verbose_name_plural = 'Perdas/Desperdícios'
    
    def __str__(self):
        return f"Perda de {self.quantidade} {self.produto.nome} em {self.data.strftime('%d/%m/%Y')}"
