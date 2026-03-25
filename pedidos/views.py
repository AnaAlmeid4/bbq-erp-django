from django.shortcuts import render, redirect, get_object_or_404
from django.utils.timezone import localdate, now
from django.db.models import Sum, Count
from django.db.models.functions import TruncDate
from django.contrib import messages
from .models import Pedido, Estoque, Preco, NotaFiscal, Produto, EstoqueItem, ItemPedido
from .forms import PedidoForm
from collections import defaultdict
from decimal import Decimal


# FUNÇÃO AUXILIAR: Buscar nota fiscal vigente para uma data
def obter_nota_fiscal_para_data(data):
    """
    Busca a nota fiscal mais apropriada para uma data específica.
    Estratégia:
    1. Tenta nota com data exata que tenha itens
    2. Tenta nota com data anterior que tenha itens
    3. Tenta última nota registrada (mesmo sem itens)
    """
    # Tentar com data exata
    nota = NotaFiscal.objects.filter(
        data=data,
        itens_nota__isnull=False
    ).distinct().order_by('-data_cadastro').first()
    
    if not nota:
        # Tentar com data anterior - pega a mais recente anterior
        nota = NotaFiscal.objects.filter(
            data__lte=data,
            itens_nota__isnull=False
        ).distinct().order_by('-data', '-data_cadastro').first()
    
    if not nota:
        # Último recurso: qualquer nota registrada - pega a mais recente
        nota = NotaFiscal.objects.exclude(
            itens_nota__isnull=True
        ).order_by('-data', '-data_cadastro').first()
    
    # Verificar se a nota tem itens válidos
    if nota and not nota.itens_nota.exists():
        return None
    
    return nota


# PEDIDOS PENDENTES (não entregues e não aguardando)
def pedidos_pendentes(request):
    pedidos = Pedido.objects.filter(
        data_hora_entrega__isnull=True,
        aguardando=False
    ).order_by('data_hora_pedido')
    
    # Calcular totais para a churrasqueira (campos antigos)
    total_carne = sum(p.carne for p in pedidos)
    total_carne_legume = sum(p.carne_legume for p in pedidos)
    total_queijinho = sum(p.queijinho for p in pedidos)
    total_linguica = sum(p.linguica for p in pedidos)
    total_frango = sum(p.frango for p in pedidos)
    
    # Calcular totais dos produtos dinâmicos
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    totais_produtos = {}
    
    for produto in produtos:
        total = sum(
            item.quantidade 
            for pedido in pedidos 
            for item in pedido.itens.filter(produto=produto)
        )
        totais_produtos[produto.id] = {
            'nome': produto.nome,
            'total': total
        }
    
    return render(request, 'pedidos/pendentes.html', {
        'pedidos': pedidos,
        'total_carne': total_carne,
        'total_carne_legume': total_carne_legume,
        'total_queijinho': total_queijinho,
        'total_linguica': total_linguica,
        'total_frango': total_frango,
        'produtos': produtos,
        'totais_produtos': totais_produtos,
    })


# MARCAR COMO AGUARDANDO
def marcar_aguardando(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    pedido.aguardando = True
    pedido.save()
    return redirect('pendentes')


# LISTAR PEDIDOS AGUARDANDO
def pedidos_aguardando(request):
    pedidos = Pedido.objects.filter(
        aguardando=True,
        data_hora_entrega__isnull=True
    ).order_by('-data_hora_pedido')
    return render(request, 'pedidos/aguardando.html', {'pedidos': pedidos})


# LISTAR ENTREGUES
def pedidos_entregues(request):
    from datetime import datetime
    
    # Pegar ano do filtro ou usar ano atual
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    # Buscar todos os anos disponíveis
    anos_disponiveis = Pedido.objects.filter(
        data_hora_entrega__isnull=False
    ).dates('data_hora_entrega', 'year', order='DESC')
    anos_disponiveis = [data.year for data in anos_disponiveis]
    
    pedidos = Pedido.objects.filter(
        data_hora_entrega__isnull=False,
        data_hora_entrega__year=ano_selecionado
    ).order_by('-data_hora_entrega')
    
    return render(request, 'pedidos/entregues.html', {
        'pedidos': pedidos,
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_disponiveis
    })


# MARCAR COMO ENTREGUE
def marcar_entregue(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    pedido.data_hora_entrega = now()
    pedido.aguardando = False
    pedido.save()
    return redirect('pendentes')


# MARCAR COMO PAGO
def marcar_pago(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    pedido.pago = True
    pedido.save()
    return redirect('entregues')


# GERENCIAR ESTOQUE - REMOVIDO (Use o Admin: /admin/)
# def gerenciar_estoque(request):
#     estoque = Estoque.objects.first()
#     if request.method == "POST":
#         estoque.carne = int(request.POST.get("carne", estoque.carne))
#         estoque.carne_legume = int(request.POST.get("carne_legume", estoque.carne_legume))
#         estoque.queijinho = int(request.POST.get("queijinho", estoque.queijinho))
#         estoque.linguica = int(request.POST.get("linguica", estoque.linguica))
#         estoque.frango = int(request.POST.get("frango", estoque.frango))
#         estoque.save()
#         return redirect('gerenciar_estoque')
#     return render(request, 'pedidos/estoque.html', {"estoque": estoque})


# NOVO PEDIDO
def novo_pedido(request):
    estoque = Estoque.objects.first()
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    estoques_produtos = {e.produto.id: e.quantidade for e in EstoqueItem.objects.select_related('produto')}
    
    form = PedidoForm()

    if request.method == "POST":
        form = PedidoForm(request.POST)
        
        if not form.is_valid():
            # Renderizar com erros
            produtos_com_estoque = []
            for produto in produtos:
                field_name = f'produto_{produto.id}'
                produtos_com_estoque.append({
                    'produto': produto,
                    'estoque': estoques_produtos.get(produto.id, 0),
                    'field': form[field_name] if field_name in form.fields else None
                })
            return render(request, 'pedidos/novo_pedido.html', {
                'form': form,
                'estoque': estoque,
                'produtos': produtos,
                'produtos_com_estoque': produtos_com_estoque
            })
            
        pedido = form.save()

        # Diminuir estoque antigo (legacy) - garantir que não sejam None
        e = estoque
        dados = form.cleaned_data
        e.carne = (e.carne or 0) - (dados.get('carne') or 0)
        e.carne_legume = (e.carne_legume or 0) - (dados.get('carne_legume') or 0)
        e.queijinho = (e.queijinho or 0) - (dados.get('queijinho') or 0)
        e.linguica = (e.linguica or 0) - (dados.get('linguica') or 0)
        e.frango = (e.frango or 0) - (dados.get('frango') or 0)
        e.save()
        
        # Processar produtos dinâmicos (pegar do POST porque usamos HTML manual)
        for produto in produtos:
            field_name = f'produto_{produto.id}'
            quantidade_str = request.POST.get(field_name, '0')
            try:
                quantidade = int(quantidade_str) if quantidade_str else 0
            except (ValueError, TypeError):
                quantidade = 0
            
            if quantidade > 0:
                # Criar ItemPedido
                ItemPedido.objects.create(
                    pedido=pedido,
                    produto=produto,
                    quantidade=quantidade,
                    preco_unitario=produto.preco
                )
                
                # Diminuir estoque do produto
                estoque_item = EstoqueItem.objects.filter(produto=produto).first()
                if estoque_item:
                    estoque_item.quantidade -= quantidade
                    estoque_item.save()
        return redirect('pendentes')

    # Preparar lista de produtos com informações de estoque e campos do form
    produtos_com_estoque = []
    for produto in produtos:
        field_name = f'produto_{produto.id}'
        produtos_com_estoque.append({
            'produto': produto,
            'estoque': estoques_produtos.get(produto.id, 0),
            'field': form[field_name] if field_name in form.fields else None
        })
    
    return render(request, 'pedidos/novo_pedido.html', {
        'form': form,
        'estoque': estoque,
        'produtos': produtos,
        'produtos_com_estoque': produtos_com_estoque
    })


# RELATÓRIO DIÁRIO
def relatorio_diario(request):
    from django.http import HttpResponse
    import csv
    from datetime import datetime
    
    # Pegar ano do filtro ou usar ano atual
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    # Buscar todos os anos disponíveis
    anos_disponiveis = Pedido.objects.filter(
        data_hora_entrega__isnull=False
    ).dates('data_hora_entrega', 'year', order='DESC')
    anos_disponiveis = [data.year for data in anos_disponiveis]
    
    # Pegar data do filtro ou usar hoje
    data_filtro = request.GET.get('data', '')
    if data_filtro:
        try:
            data_selecionada = datetime.strptime(data_filtro, '%Y-%m-%d').date()
        except ValueError:
            data_selecionada = localdate()
    else:
        data_selecionada = localdate()
    
    pedidos = Pedido.objects.filter(
        data_hora_entrega__date=data_selecionada
    )

    # Calcular totais por produto dinâmico
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    totais_produtos = {}
    for produto in produtos:
        total = sum(
            item.quantidade 
            for pedido in pedidos 
            for item in pedido.itens.filter(produto=produto)
        )
        totais_produtos[produto.slug] = total
    
    total_valor = sum(p.total() for p in pedidos)
    
    # Se solicitou download CSV
    if request.GET.get('download') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="relatorio_{data_selecionada}.csv"'
        response.write('\ufeff')  # BOM para Excel abrir corretamente em UTF-8
        
        writer = csv.writer(response, delimiter=';')
        writer.writerow(['Relatório de Vendas - ' + data_selecionada.strftime('%d/%m/%Y')])
        writer.writerow([])
        writer.writerow(['RESUMO'])
        writer.writerow(['Item', 'Quantidade'])
        
        # Produtos dinâmicos
        for produto in produtos:
            if totais_produtos.get(produto.id, {}).get('total', 0) > 0:
                writer.writerow([produto.nome, totais_produtos[produto.id]['total']])
        
        writer.writerow(['TOTAL VALOR', f'R$ {total_valor:.2f}'])
        writer.writerow([])
        writer.writerow(['PEDIDOS DO DIA'])
        header = ['Apartamento', 'Hora Entrega'] + [p.nome for p in produtos] + ['Total']
        writer.writerow(header)
        
        for p in pedidos:
            row = [p.apartamento, p.data_hora_entrega.strftime('%H:%M')]
            
            # Adicionar quantidade de cada produto
            for produto in produtos:
                qtd = sum(item.quantidade for item in p.itens.filter(produto=produto))
                row.append(qtd)
            
            row.append(f'R$ {p.total():.2f}')
            writer.writerow(row)
        
        return response

    return render(request, "pedidos/relatorio.html", {
        "pedidos": pedidos,
        "data_selecionada": data_selecionada,
        "produtos": produtos,
        "totais_produtos": totais_produtos,
        "total_valor": total_valor,
        "ano_selecionado": ano_selecionado,
        "anos_disponiveis": anos_disponiveis,
    })

def get_preco():
    preco = Preco.objects.first()
    if not preco:
        preco = Preco.objects.create()
    return preco

def gerenciar_precos(request):
    preco = get_preco()

    if request.method == "POST":
        preco.carne = request.POST.get("carne") or preco.carne
        preco.carne_legume = request.POST.get("carne_legume") or preco.carne_legume
        preco.queijinho = request.POST.get("queijinho") or preco.queijinho
        preco.linguica = request.POST.get("linguica") or preco.linguica
        preco.frango = request.POST.get("frango") or preco.frango
        preco.save()
        return redirect('gerenciar_precos')

    return render(request, "pedidos/precos.html", {"preco": preco})


# EDITAR PEDIDO
def editar_pedido(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    
    if request.method == "POST":
        form = PedidoForm(request.POST, instance=pedido)
        if form.is_valid():
            # Atualizar apenas apartamento e celular
            pedido.apartamento = form.cleaned_data['apartamento']
            pedido.celular = form.cleaned_data.get('celular', '')
            pedido.save()
            
            # Processar todos os produtos
            for produto in produtos:
                nova_quantidade = int(request.POST.get(f'produto_{produto.id}', 0) or 0)
                item_existente = pedido.itens.filter(produto=produto).first()
                
                if item_existente:
                    # Atualizar item existente
                    quantidade_anterior = item_existente.quantidade
                    diferenca = nova_quantidade - quantidade_anterior
                    
                    if nova_quantidade == 0:
                        # Remover item se quantidade for zero
                        item_existente.delete()
                    else:
                        item_existente.quantidade = nova_quantidade
                        item_existente.save()
                    
                    # Ajustar estoque
                    estoque_item = EstoqueItem.objects.filter(produto=produto).first()
                    if estoque_item:
                        estoque_item.quantidade -= diferenca
                        estoque_item.save()
                else:
                    # Criar novo item se quantidade > 0
                    if nova_quantidade > 0:
                        ItemPedido.objects.create(
                            pedido=pedido,
                            produto=produto,
                            quantidade=nova_quantidade,
                            preco_unitario=produto.preco
                        )
                        # Diminuir estoque
                        estoque_item = EstoqueItem.objects.filter(produto=produto).first()
                        if estoque_item:
                            estoque_item.quantidade -= nova_quantidade
                            estoque_item.save()
            
            # Redirecionar para entregues se o pedido já foi entregue
            if pedido.data_hora_entrega:
                return redirect('entregues')
            else:
                return redirect('pendentes')
    else:
        form = PedidoForm(instance=pedido)
    
    # Criar dicionário de itens existentes para fácil acesso no template
    itens_dict = {item.produto.id: item for item in pedido.itens.all()}
    
    return render(request, 'pedidos/editar_pedido.html', {
        'form': form,
        'pedido': pedido,
        'produtos': produtos,
        'itens_dict': itens_dict
    })


# ANÁLISE DE CUSTOS E LUCROS
def analise_custos(request):
    from datetime import datetime, date, timedelta
    
    estoque = Estoque.objects.first()
    preco = get_preco()
    
    # Pegar ano do filtro ou usar ano atual
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    # Buscar todos os anos disponíveis (pedidos e notas fiscais)
    anos_pedidos = Pedido.objects.filter(
        data_hora_entrega__isnull=False
    ).dates('data_hora_entrega', 'year', order='DESC')
    anos_notas = NotaFiscal.objects.all().dates('data', 'year', order='DESC')
    anos_disponiveis = sorted(set([data.year for data in anos_pedidos] + [data.year for data in anos_notas]), reverse=True)
    
    # Pegar período selecionado
    data_inicio_str = request.GET.get('data_inicio', '')
    data_fim_str = request.GET.get('data_fim', '')
    
    if data_inicio_str and data_fim_str:
        try:
            data_inicio = datetime.strptime(data_inicio_str, '%Y-%m-%d').date()
            data_fim = datetime.strptime(data_fim_str, '%Y-%m-%d').date()
            # Validar que as datas estão no ano selecionado
            if data_inicio.year != ano_selecionado or data_fim.year != ano_selecionado:
                # Ajustar para o ano selecionado
                data_inicio = date(ano_selecionado, 1, 1)
                data_fim = date(ano_selecionado, 12, 31)
        except ValueError:
            data_inicio = date(ano_selecionado, 1, 1)
            data_fim = date(ano_selecionado, 12, 31)
    else:
        # Padrão: todo o ano selecionado
        data_inicio = date(ano_selecionado, 1, 1)
        data_fim = date(ano_selecionado, 12, 31)
    
    if request.method == "POST":
        # Registrar nova compra/gasto
        data_compra = request.POST.get('data_nota')
        if data_compra:
            data_compra = datetime.strptime(data_compra, '%Y-%m-%d').date()
        else:
            data_compra = localdate()
        
        # Função auxiliar para converter valores vazios
        def get_float(key):
            val = request.POST.get(key, '0')
            try:
                return float(val) if val else 0.0
            except ValueError:
                return 0.0
        
        def get_int(key):
            val = request.POST.get(key, '0')
            try:
                return int(val) if val else 0
            except ValueError:
                return 0
        
        # Criar nota fiscal (campos legacy zerados)
        nota = NotaFiscal.objects.create(
            data=data_compra,
            descricao=request.POST.get('descricao', ''),
            custo_carne=0,
            custo_carne_legume=0,
            custo_queijinho=0,
            custo_linguica=0,
            custo_frango=0,
            qtd_carne=0,
            qtd_carne_legume=0,
            qtd_queijinho=0,
            qtd_linguica=0,
            qtd_frango=0,
        )
        
        # Criar ItemNotaFiscal para cada produto
        from .models import ItemNotaFiscal
        produtos_ativos = Produto.objects.filter(ativo=True)
        
        # Variável para guardar o custo total da carne (será dividido entre carne normal e com legume)
        custo_total_carne = 0
        qtd_carne_normal = 0
        qtd_carne_legume = 0
        produto_carne = None
        produto_carne_legume = None
        
        # Primeira passagem: coletar informações de carne
        for produto in produtos_ativos:
            if produto.slug == 'carne':
                custo_total_carne = get_float(f'custo_produto_{produto.id}')
                qtd_carne_normal = get_int(f'qtd_produto_{produto.id}')
                produto_carne = produto
            elif produto.slug == 'carne-legume':
                qtd_carne_legume = get_int(f'qtd_produto_{produto.id}')
                produto_carne_legume = produto
        
        # Criar itens de nota fiscal
        for produto in produtos_ativos:
            if produto.slug == 'carne':
                # Carne normal - distribuir custo proporcionalmente
                if qtd_carne_normal > 0 and custo_total_carne > 0:
                    total_espetos = qtd_carne_normal + qtd_carne_legume
                    if total_espetos > 0:
                        custo_carne_normal = (custo_total_carne / total_espetos) * qtd_carne_normal
                        custo_unit = custo_carne_normal / qtd_carne_normal if qtd_carne_normal > 0 else 0
                        ItemNotaFiscal.objects.create(
                            nota=nota,
                            produto=produto,
                            custo_total=custo_carne_normal,
                            quantidade_produzida=qtd_carne_normal,
                            preco_custo_unitario=Decimal(str(custo_unit))
                        )
            elif produto.slug == 'carne-legume':
                # Carne com legume - distribuir custo proporcionalmente
                if qtd_carne_legume > 0 and custo_total_carne > 0:
                    total_espetos = qtd_carne_normal + qtd_carne_legume
                    if total_espetos > 0:
                        custo_carne_com_legume = (custo_total_carne / total_espetos) * qtd_carne_legume
                        custo_unit = custo_carne_com_legume / qtd_carne_legume if qtd_carne_legume > 0 else 0
                        ItemNotaFiscal.objects.create(
                            nota=nota,
                            produto=produto,
                            custo_total=custo_carne_com_legume,
                            quantidade_produzida=qtd_carne_legume,
                            preco_custo_unitario=Decimal(str(custo_unit))
                        )
            else:
                # Outros produtos - comportamento normal
                custo = get_float(f'custo_produto_{produto.id}')
                quantidade = get_int(f'qtd_produto_{produto.id}')
                
                if quantidade > 0 and custo > 0:
                    custo_unit = custo / quantidade if quantidade > 0 else 0
                    ItemNotaFiscal.objects.create(
                        nota=nota,
                        produto=produto,
                        custo_total=custo,
                        quantidade_produzida=quantidade,
                        preco_custo_unitario=Decimal(str(custo_unit))
                    )
        
        # ATUALIZAR ESTOQUE AUTOMATICAMENTE
        # Para carne: atualizar estoque de carne
        if qtd_carne_normal > 0 and produto_carne:
            estoque_carne, created = EstoqueItem.objects.get_or_create(
                produto=produto_carne,
                defaults={'quantidade': 0}
            )
            estoque_carne.quantidade += qtd_carne_normal
            estoque_carne.save()
            messages.success(request, f'✓ Estoque de Carne atualizado: +{qtd_carne_normal} unidades')
        
        # Para carne com legume: atualizar estoque de carne com legume
        if qtd_carne_legume > 0 and produto_carne_legume:
            estoque_carne_legume, created = EstoqueItem.objects.get_or_create(
                produto=produto_carne_legume,
                defaults={'quantidade': 0}
            )
            estoque_carne_legume.quantidade += qtd_carne_legume
            estoque_carne_legume.save()
            messages.success(request, f'✓ Estoque de Carne c/ Legume atualizado: +{qtd_carne_legume} unidades')
        
        # Para outros produtos: atualizar estoque normalmente
        for produto in produtos_ativos:
            if produto.slug not in ['carne', 'carne-legume', 'carne-com-legume']:
                quantidade = get_int(f'qtd_produto_{produto.id}')
                if quantidade > 0:
                    estoque_item, created = EstoqueItem.objects.get_or_create(
                        produto=produto,
                        defaults={'quantidade': 0}
                    )
                    estoque_item.quantidade += quantidade
                    estoque_item.save()
                    messages.success(request, f'✓ Estoque de {produto.nome} atualizado: +{quantidade} unidades')
        
        messages.success(request, '✅ Compra registrada com sucesso!')
        return redirect(f'/custos/?data_inicio={data_compra.strftime("%Y-%m-%d")}&data_fim={data_compra.strftime("%Y-%m-%d")}')
    
    # Buscar vendas do período
    pedidos_periodo = Pedido.objects.filter(
        data_hora_entrega__date__gte=data_inicio,
        data_hora_entrega__date__lte=data_fim
    )
    
    # Calcular totais vendidos no período (produtos dinâmicos)
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    total_vendido = {}
    for produto in produtos:
        total = sum(
            item.quantidade 
            for pedido in pedidos_periodo 
            for item in pedido.itens.filter(produto=produto)
        )
        total_vendido[produto.slug] = {
            'nome': produto.nome,
            'total': total,
            'produto': produto
        }
    
    # Buscar compras/gastos do período
    notas_periodo = NotaFiscal.objects.filter(
        data__gte=data_inicio,
        data__lte=data_fim
    )
    
    # Calcular custo APENAS dos espetos vendidos no período
    # Usar a nota fiscal vigente em cada dia (a mais recente anterior ou no mesmo dia)
    custo_dos_vendidos = Decimal('0')
    
    # Agrupar pedidos por data para usar a nota fiscal correta de cada dia
    from itertools import groupby
    from operator import attrgetter
    
    # Ordenar pedidos por data
    pedidos_sorted = sorted(pedidos_periodo, key=lambda p: p.data_hora_entrega.date() if p.data_hora_entrega else None)
    
    for data_pedido, pedidos_dia in groupby(pedidos_sorted, key=lambda p: p.data_hora_entrega.date() if p.data_hora_entrega else None):
        if not data_pedido:
            continue
            
        # Encontrar a nota fiscal vigente nesse dia (mais recente anterior ou igual)
        nota_vigente = NotaFiscal.objects.filter(data__lte=data_pedido).order_by('-data').first()
        
        if not nota_vigente:
            continue
        
        # Calcular custo de cada produto vendido nesse dia
        for pedido in list(pedidos_dia):
            for item_pedido in pedido.itens.all():
                # Buscar o custo unitário do produto na nota fiscal vigente
                item_nota = nota_vigente.itens_nota.filter(produto=item_pedido.produto).first()
                if item_nota:
                    # Usar o custo unitário congelado ou calculado
                    custo_unit = item_nota.custo_unitario()
                    custo_dos_vendidos += item_pedido.quantidade * custo_unit
    
    # Calcular investimento total do período
    investimento_periodo = sum(nota.total_investido() for nota in notas_periodo)
    
    # Calcular custo das perdas no período
    from .models import Perda
    perdas_periodo = Perda.objects.filter(
        data__gte=data_inicio,
        data__lte=data_fim
    )
    
    custo_perdas = Decimal('0')
    for perda in perdas_periodo:
        # Buscar custo unitário do produto na nota fiscal mais recente que tenha esse produto
        nota_com_produto = NotaFiscal.objects.filter(
            data__lte=perda.data,
            itens_nota__produto=perda.produto,
            itens_nota__quantidade_produzida__gt=0
        ).order_by('-data').first()
        
        if nota_com_produto:
            item_nota = nota_com_produto.itens_nota.filter(produto=perda.produto).first()
            if item_nota:
                custo_perdas += perda.quantidade * item_nota.custo_unitario()
    
    # Calcular receita do período
    receita_periodo = sum(p.total() for p in pedidos_periodo)
    
    # Calcular lucro realizado (baseado apenas no que foi vendido, MENOS as perdas)
    lucro_realizado = receita_periodo - custo_dos_vendidos - custo_perdas if custo_dos_vendidos > 0 else None
    margem_realizada = (lucro_realizado / receita_periodo * 100) if lucro_realizado and receita_periodo > 0 else None
    
    # Calcular lucro considerando todo o investimento (mostra se gastou mais que vendeu)
    resultado_periodo = receita_periodo - investimento_periodo
    
    # Listar todas as notas fiscais (histórico)
    todas_notas = NotaFiscal.objects.all()[:30]  # Últimas 30
    
    # Verificar se é período único (mesmo dia) ou múltiplos dias
    dias_no_periodo = (data_fim - data_inicio).days + 1
    
    return render(request, 'pedidos/analise_custos.html', {
        'estoque': estoque,
        'preco': preco,
        'data_inicio': data_inicio,
        'data_fim': data_fim,
        'dias_no_periodo': dias_no_periodo,
        'pedidos_periodo': pedidos_periodo,
        'total_vendido': total_vendido,
        'produtos': produtos,
        'notas_periodo': notas_periodo,
        'investimento_periodo': investimento_periodo,
        'custo_dos_vendidos': custo_dos_vendidos,
        'custo_perdas': custo_perdas,
        'perdas_periodo': perdas_periodo,
        'receita_periodo': receita_periodo,
        'lucro_realizado': lucro_realizado,
        'margem_realizada': margem_realizada,
        'resultado_periodo': resultado_periodo,
        'todas_notas': todas_notas,
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_disponiveis,
    })


# DASHBOARD
def dashboard(request):
    from datetime import datetime
    
    # Pegar ano do filtro ou usar ano atual
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    # Buscar todos os anos disponíveis
    anos_disponiveis = Pedido.objects.filter(
        data_hora_entrega__isnull=False
    ).dates('data_hora_entrega', 'year', order='DESC')
    anos_disponiveis = [data.year for data in anos_disponiveis]
    
    # Buscar todas as datas únicas de pedidos entregues no ano selecionado
    pedidos_entregues = Pedido.objects.filter(
        data_hora_entrega__isnull=False,
        data_hora_entrega__year=ano_selecionado
    )
    datas_unicas = pedidos_entregues.annotate(
        data=TruncDate('data_hora_entrega')
    ).values_list('data', flat=True).distinct().order_by('-data')
    
    # Buscar produtos ativos
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    
    # Calcular valores de venda por dia
    dias_stats = []
    total_geral_vendas = Decimal('0')
    total_geral_lucro = Decimal('0')
    
    for data in datas_unicas:
        pedidos_dia = Pedido.objects.filter(data_hora_entrega__date=data)
        total_vendas = pedidos_dia.count()
        valor_vendas = sum(p.total() for p in pedidos_dia)
        
        # Calcular totais por produto dinâmico
        totais_produtos = {}
        total_espetos = 0
        for produto in produtos:
            total = sum(
                item.quantidade 
                for pedido in pedidos_dia 
                for item in pedido.itens.filter(produto=produto)
            )
            totais_produtos[produto.slug] = total
            total_espetos += total
        
        # Fallback: somar campos legados se não houver itens dinâmicos
        if total_espetos == 0:
            totais_produtos['carne'] = sum(p.carne for p in pedidos_dia)
            totais_produtos['carne-legume'] = sum(p.carne_legume for p in pedidos_dia)
            totais_produtos['queijinho'] = sum(p.queijinho for p in pedidos_dia)
            totais_produtos['linguica'] = sum(p.linguica for p in pedidos_dia)
            totais_produtos['frango'] = sum(p.frango for p in pedidos_dia)
            total_espetos = sum(totais_produtos.values())
        
        # Tentar calcular lucro se houver nota fiscal
        nota = obter_nota_fiscal_para_data(data)
        
        if nota and nota.itens_nota.exists():
            custo_dia = Decimal('0')
            # Calcular custo usando ItemNotaFiscal
            for produto in produtos:
                quantidade = totais_produtos.get(produto.slug, 0)
                if quantidade > 0:
                    item_nota = nota.itens_nota.filter(produto=produto).first()
                    if item_nota and item_nota.quantidade_produzida > 0:
                        # Usar custo unitário congelado ou calculado
                        custo_unitario = item_nota.custo_unitario()
                        custo_dia += quantidade * custo_unitario
            lucro_dia = valor_vendas - custo_dia
        else:
            custo_dia = None
            lucro_dia = None
        
        dias_stats.append({
            'data': data,
            'total_vendas': total_vendas,
            'valor_vendas': valor_vendas,
            'total_kafta': totais_produtos.get('kafta', 0),
            'total_carne': totais_produtos.get('carne', 0),
            'total_carne_legume': totais_produtos.get('carne-legume', 0),
            'total_queijinho': totais_produtos.get('queijinho', 0),
            'total_linguica': totais_produtos.get('linguica', 0),
            'total_frango': totais_produtos.get('frango', 0),
            'total_coracaozinho': totais_produtos.get('coracaozinho', 0),
            'total_espetos': total_espetos,
            'custo_dia': custo_dia,
            'lucro_dia': lucro_dia,
            'margem': ((lucro_dia / valor_vendas * 100) if lucro_dia and valor_vendas > 0 else None)
        })
        
        total_geral_vendas += valor_vendas
        if lucro_dia:
            total_geral_lucro += lucro_dia
    
    # Estatísticas gerais
    if dias_stats:
        media_vendas = total_geral_vendas / len(dias_stats)
        media_lucro = total_geral_lucro / len(dias_stats) if total_geral_lucro > 0 else 0
        melhor_dia = max(dias_stats, key=lambda x: x['valor_vendas'])
        
        # Total de espetos vendidos (todos os tempos)
        total_espetos = sum(d['total_espetos'] for d in dias_stats)
    else:
        media_vendas = 0
        media_lucro = 0
        melhor_dia = None
        total_espetos = 0
    
    return render(request, 'pedidos/dashboard.html', {
        'dias_stats': dias_stats,
        'total_geral_vendas': total_geral_vendas,
        'total_geral_lucro': total_geral_lucro,
        'media_vendas': media_vendas,
        'media_lucro': media_lucro,
        'melhor_dia': melhor_dia,
        'total_espetos': total_espetos,
        'total_dias': len(dias_stats),
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_disponiveis,
    })


# DASHBOARD DE APARTAMENTOS
def dashboard_apartamentos(request):
    from django.db.models import Count, Sum
    
    # Contar pedidos por apartamento (todos os anos)
    apartamentos_stats = Pedido.objects.values('apartamento').annotate(
        total_pedidos=Count('id'),
        total_gasto=Sum('id')  # Placeholder, vamos calcular manualmente
    ).order_by('-total_pedidos')
    
    # Calcular o gasto total de cada apartamento
    dados_apartamentos = []
    for apto_stat in apartamentos_stats:
        apartamento = apto_stat['apartamento']
        pedidos = Pedido.objects.filter(apartamento=apartamento)
        total_pedidos = pedidos.count()
        total_gasto = sum(p.total() for p in pedidos)
        
        dados_apartamentos.append({
            'apartamento': apartamento,
            'total_pedidos': total_pedidos,
            'total_gasto': total_gasto,
            'ticket_medio': total_gasto / total_pedidos if total_pedidos > 0 else 0
        })
    
    # Ordenar por total de pedidos
    dados_apartamentos.sort(key=lambda x: x['total_pedidos'], reverse=True)
    
    # Top 10 apartamentos
    top_apartamentos = dados_apartamentos[:10]
    
    # Estatísticas gerais
    total_apartamentos = len(dados_apartamentos)
    total_pedidos_geral = sum(d['total_pedidos'] for d in dados_apartamentos)
    
    return render(request, 'pedidos/dashboard_apartamentos.html', {
        'dados_apartamentos': dados_apartamentos,
        'top_apartamentos': top_apartamentos,
        'total_apartamentos': total_apartamentos,
        'total_pedidos_geral': total_pedidos_geral,
    })


# DELETAR PEDIDO
def deletar_pedido(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    
    if request.method == "POST":
        # Restaurar estoque dos produtos dinâmicos
        for item in pedido.itens.all():
            estoque_item = EstoqueItem.objects.filter(produto=item.produto).first()
            if estoque_item:
                estoque_item.quantidade += item.quantidade
                estoque_item.save()
        
        # Restaurar estoque legacy (se houver)
        estoque = Estoque.objects.first()
        if estoque:
            estoque.carne = (estoque.carne or 0) + (pedido.carne or 0)
            estoque.carne_legume = (estoque.carne_legume or 0) + (pedido.carne_legume or 0)
            estoque.queijinho = (estoque.queijinho or 0) + (pedido.queijinho or 0)
            estoque.linguica = (estoque.linguica or 0) + (pedido.linguica or 0)
            estoque.frango = (estoque.frango or 0) + (pedido.frango or 0)
            estoque.save()
        
        pedido.delete()
        return redirect('pendentes')
    
    return redirect('entregues')

# DASHBOARD DE PRODUTOS MAIS VENDIDOS
def dashboard_produtos(request):
    from datetime import datetime
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    anos_disponiveis = Pedido.objects.dates('data_hora_entrega', 'year', order='DESC')
    anos_lista = [data.year for data in anos_disponiveis]
    if datetime.now().year not in anos_lista:
        anos_lista.insert(0, datetime.now().year)
    pedidos = Pedido.objects.filter(data_hora_entrega__year=ano_selecionado, data_hora_entrega__isnull=False)
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    vendas_produtos = []
    for produto in produtos:
        quantidade_total = sum(item.quantidade for pedido in pedidos for item in pedido.itens.filter(produto=produto))
        if quantidade_total > 0:
            vendas_produtos.append({'nome': produto.nome, 'quantidade': quantidade_total})
    vendas_produtos.sort(key=lambda x: x['quantidade'], reverse=True)
    return render(request, 'pedidos/dashboard_produtos.html', {'ano_selecionado': ano_selecionado, 'anos_disponiveis': anos_lista, 'vendas_produtos': vendas_produtos})


# Views adicionais para dashboards

# DASHBOARD DE PRODUTOS MAIS VENDIDOS
def dashboard_produtos(request):
    from datetime import datetime
    from django.shortcuts import render
    from .models import Pedido, Produto, NotaFiscal
    
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    anos_disponiveis = Pedido.objects.dates('data_hora_entrega', 'year', order='DESC')
    anos_lista = [data.year for data in anos_disponiveis]
    if datetime.now().year not in anos_lista:
        anos_lista.insert(0, datetime.now().year)
    
    pedidos = Pedido.objects.filter(
        data_hora_entrega__year=ano_selecionado,
        data_hora_entrega__isnull=False
    )
    
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    vendas_produtos = []
    
    for produto in produtos:
        quantidade_total = sum(
            item.quantidade
            for pedido in pedidos
            for item in pedido.itens.filter(produto=produto)
        )
        
        if quantidade_total > 0:
            # Calcular custo e lucro do produto
            valor_vendido = Decimal('0')
            custo_produto = Decimal('0')
            
            for pedido in pedidos:
                for item in pedido.itens.filter(produto=produto):
                    valor_vendido += item.subtotal()
                    # Buscar custo na nota fiscal vigente
                    nota = obter_nota_fiscal_para_data(pedido.data_hora_entrega.date())
                    if nota:
                        item_nota = nota.itens_nota.filter(produto=produto).first()
                        if item_nota:
                            custo_produto += item.quantidade * item_nota.custo_unitario()
            
            lucro = valor_vendido - custo_produto
            margem = (lucro / valor_vendido * 100) if valor_vendido > 0 else 0
            
            vendas_produtos.append({
                'nome': produto.nome,
                'quantidade': quantidade_total,
                'valor_vendido': valor_vendido,
                'custo': custo_produto,
                'lucro': lucro,
                'margem': margem
            })
    
    vendas_produtos.sort(key=lambda x: x['quantidade'], reverse=True)
    
    return render(request, 'pedidos/dashboard_produtos.html', {
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_lista,
        'vendas_produtos': vendas_produtos,
    })


# DASHBOARD DE DIAS DA SEMANA
def dashboard_dias_semana(request):
    from datetime import datetime
    from django.shortcuts import render
    from .models import Pedido, NotaFiscal
    
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    anos_disponiveis = Pedido.objects.dates('data_hora_entrega', 'year', order='DESC')
    anos_lista = [data.year for data in anos_disponiveis]
    if datetime.now().year not in anos_lista:
        anos_lista.insert(0, datetime.now().year)
    
    pedidos = Pedido.objects.filter(
        data_hora_entrega__year=ano_selecionado,
        data_hora_entrega__isnull=False
    )
    
    dias_semana = {
        0: 'Segunda',
        1: 'Terça',
        2: 'Quarta',
        3: 'Quinta',
        4: 'Sexta',
        5: 'Sábado',
        6: 'Domingo'
    }
    
    vendas_por_dia = {dia: {'pedidos': 0, 'valor': 0, 'custo': Decimal('0')} for dia in dias_semana.values()}
    
    for pedido in pedidos:
        # Converter para horário local antes de pegar o dia da semana
        from django.utils import timezone
        data_local = timezone.localtime(pedido.data_hora_entrega)
        dia_num = data_local.weekday()
        dia_nome = dias_semana[dia_num]
        
        valor_pedido = pedido.total()
        vendas_por_dia[dia_nome]['pedidos'] += 1
        vendas_por_dia[dia_nome]['valor'] += valor_pedido
        
        # Calcular custo do pedido
        for item in pedido.itens.all():
            nota = obter_nota_fiscal_para_data(pedido.data_hora_entrega.date())
            if nota:
                item_nota = nota.itens_nota.filter(produto=item.produto).first()
                if item_nota:
                    vendas_por_dia[dia_nome]['custo'] += item.quantidade * item_nota.custo_unitario()
    
    dados_dias = []
    for dia in ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']:
        valor = vendas_por_dia[dia]['valor']
        custo = vendas_por_dia[dia]['custo']
        lucro = valor - custo
        margem = (lucro / valor * 100) if valor > 0 else 0
        
        dados_dias.append({
            'dia': dia,
            'pedidos': vendas_por_dia[dia]['pedidos'],
            'valor': valor,
            'custo': custo,
            'lucro': lucro,
            'margem': margem
        })
    
    return render(request, 'pedidos/dashboard_dias_semana.html', {
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_lista,
        'dados_dias': dados_dias,
    })


# DASHBOARD DE EVOLUÇÃO MENSAL
def dashboard_evolucao(request):
    from datetime import datetime
    from django.shortcuts import render
    from .models import Pedido, NotaFiscal
    
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    anos_disponiveis = Pedido.objects.dates('data_hora_entrega', 'year', order='DESC')
    anos_lista = [data.year for data in anos_disponiveis]
    if datetime.now().year not in anos_lista:
        anos_lista.insert(0, datetime.now().year)
    
    pedidos = Pedido.objects.filter(
        data_hora_entrega__year=ano_selecionado,
        data_hora_entrega__isnull=False
    )
    
    meses_nomes = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
                   'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro']
    
    dados_mensais = []
    for mes_num in range(1, 13):
        pedidos_mes = pedidos.filter(data_hora_entrega__month=mes_num)
        quantidade_pedidos = pedidos_mes.count()
        valor_total = sum(p.total() for p in pedidos_mes)
        
        # Calcular custo do mês
        custo_total = Decimal('0')
        for pedido in pedidos_mes:
            for item in pedido.itens.all():
                nota = obter_nota_fiscal_para_data(pedido.data_hora_entrega.date())
                if nota:
                    item_nota = nota.itens_nota.filter(produto=item.produto).first()
                    if item_nota:
                        custo_total += item.quantidade * item_nota.custo_unitario()
        
        lucro = valor_total - custo_total
        margem = (lucro / valor_total * 100) if valor_total > 0 else 0
        
        dados_mensais.append({
            'mes': meses_nomes[mes_num - 1],
            'pedidos': quantidade_pedidos,
            'valor': valor_total,
            'custo': custo_total,
            'lucro': lucro,
            'margem': margem
        })
    
    return render(request, 'pedidos/dashboard_evolucao.html', {
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_lista,
        'dados_mensais': dados_mensais,
    })


# DASHBOARD DE PREVISÃO DE ESTOQUE
def dashboard_estoque(request):
    from datetime import datetime, timedelta
    from django.shortcuts import render
    from .models import Pedido, Produto, EstoqueItem
    
    data_limite = datetime.now() - timedelta(days=30)
    pedidos_recentes = Pedido.objects.filter(
        data_hora_entrega__gte=data_limite,
        data_hora_entrega__isnull=False
    )
    
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    previsoes = []
    
    for produto in produtos:
        vendido_30dias = sum(
            item.quantidade
            for pedido in pedidos_recentes
            for item in pedido.itens.filter(produto=produto)
        )
        
        estoque_item = EstoqueItem.objects.filter(produto=produto).first()
        estoque_atual = estoque_item.quantidade if estoque_item else 0
        
        media_diaria = vendido_30dias / 30 if vendido_30dias > 0 else 0
        
        dias_ate_acabar = estoque_atual / media_diaria if media_diaria > 0 else 999
        
        if dias_ate_acabar < 3:
            status = 'crítico'
            alerta = '🔴 URGENTE'
        elif dias_ate_acabar < 7:
            status = 'alerta'
            alerta = '🟡 Atenção'
        else:
            status = 'ok'
            alerta = '🟢 OK'
        
        previsoes.append({
            'produto': produto.nome,
            'estoque_atual': estoque_atual,
            'vendido_30dias': vendido_30dias,
            'media_diaria': round(media_diaria, 1),
            'dias_ate_acabar': int(dias_ate_acabar) if dias_ate_acabar < 999 else '∞',
            'status': status,
            'alerta': alerta
        })
    
    previsoes.sort(key=lambda x: x['dias_ate_acabar'] if isinstance(x['dias_ate_acabar'], int) else 999)
    
    return render(request, 'pedidos/dashboard_estoque.html', {
        'previsoes': previsoes,
    })


# DASHBOARD COMPLETO - TODOS OS DASHBOARDS EM UMA PÁGINA
def dashboard_completo(request):
    from datetime import datetime, timedelta
    
    # Pegar ano do filtro ou usar ano atual
    ano_filtro = request.GET.get('ano', '')
    if ano_filtro:
        try:
            ano_selecionado = int(ano_filtro)
        except ValueError:
            ano_selecionado = datetime.now().year
    else:
        ano_selecionado = datetime.now().year
    
    # Anos disponíveis
    anos_disponiveis = Pedido.objects.dates('data_hora_entrega', 'year', order='DESC')
    anos_lista = [data.year for data in anos_disponiveis]
    if datetime.now().year not in anos_lista:
        anos_lista.insert(0, datetime.now().year)
    
    # Buscar pedidos do ano
    pedidos = Pedido.objects.filter(
        data_hora_entrega__year=ano_selecionado,
        data_hora_entrega__isnull=False
    )
    
    # 1. PRODUTOS MAIS VENDIDOS
    produtos = Produto.objects.filter(ativo=True).order_by('ordem')
    vendas_produtos = []
    
    for produto in produtos:
        quantidade_total = sum(
            item.quantidade
            for pedido in pedidos
            for item in pedido.itens.filter(produto=produto)
        )
        
        if quantidade_total > 0:
            vendas_produtos.append({
                'nome': produto.nome,
                'quantidade': quantidade_total
            })
    
    vendas_produtos.sort(key=lambda x: x['quantidade'], reverse=True)
    
    # 2. DIAS DA SEMANA
    dias_semana = {
        0: 'Segunda',
        1: 'Terça',
        2: 'Quarta',
        3: 'Quinta',
        4: 'Sexta',
        5: 'Sábado',
        6: 'Domingo'
    }
    
    vendas_por_dia = {dia: {'pedidos': 0, 'valor': 0} for dia in dias_semana.values()}
    
    from django.utils import timezone
    for pedido in pedidos:
        # Converter para horário local antes de pegar o dia da semana
        data_local = timezone.localtime(pedido.data_hora_entrega)
        dia_num = data_local.weekday()
        dia_nome = dias_semana[dia_num]
        vendas_por_dia[dia_nome]['pedidos'] += 1
        vendas_por_dia[dia_nome]['valor'] += pedido.total()
    
    dados_dias = []
    for dia in ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']:
        dados_dias.append({
            'dia': dia,
            'pedidos': vendas_por_dia[dia]['pedidos'],
            'valor': vendas_por_dia[dia]['valor']
        })
    
    # 3. EVOLUÇÃO MENSAL
    meses_nomes = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
                   'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro']
    
    dados_mensais = []
    for mes_num in range(1, 13):
        pedidos_mes = pedidos.filter(data_hora_entrega__month=mes_num)
        quantidade_pedidos = pedidos_mes.count()
        valor_total = sum(p.total() for p in pedidos_mes)
        
        dados_mensais.append({
            'mes': meses_nomes[mes_num - 1],
            'pedidos': quantidade_pedidos,
            'valor': valor_total
        })
    
    # 4. PREVISÃO DE ESTOQUE
    data_limite = datetime.now() - timedelta(days=30)
    pedidos_recentes = Pedido.objects.filter(
        data_hora_entrega__gte=data_limite,
        data_hora_entrega__isnull=False
    )
    
    previsoes = []
    
    for produto in produtos:
        vendido_30dias = sum(
            item.quantidade
            for pedido in pedidos_recentes
            for item in pedido.itens.filter(produto=produto)
        )
        
        estoque_item = EstoqueItem.objects.filter(produto=produto).first()
        estoque_atual = estoque_item.quantidade if estoque_item else 0
        
        media_diaria = vendido_30dias / 30 if vendido_30dias > 0 else 0
        
        dias_ate_acabar = estoque_atual / media_diaria if media_diaria > 0 else 999
        
        if dias_ate_acabar < 3:
            status = 'crítico'
            alerta = '🔴 URGENTE'
        elif dias_ate_acabar < 7:
            status = 'alerta'
            alerta = '🟡 Atenção'
        else:
            status = 'ok'
            alerta = '🟢 OK'
        
        previsoes.append({
            'produto': produto.nome,
            'estoque_atual': estoque_atual,
            'vendido_30dias': vendido_30dias,
            'media_diaria': round(media_diaria, 1),
            'dias_ate_acabar': int(dias_ate_acabar) if dias_ate_acabar < 999 else '∞',
            'status': status,
            'alerta': alerta
        })
    
    previsoes.sort(key=lambda x: x['dias_ate_acabar'] if isinstance(x['dias_ate_acabar'], int) else 999)
    
    # 5. BLOCOS - TODOS OS ANOS
    from collections import defaultdict
    pedidos_todos_anos = Pedido.objects.filter(data_hora_entrega__isnull=False)
    apartamentos_por_bloco = defaultdict(set)
    
    for pedido in pedidos_todos_anos:
        apartamento = pedido.apartamento.strip()
        if apartamento and len(apartamento) > 0:
            bloco = apartamento[0].upper()
            if bloco.isalpha() and len(apartamento) > 1 and apartamento[1:].replace(' ', '').isdigit():
                apartamentos_por_bloco[bloco].add(apartamento)
    
    dados_blocos = []
    for bloco in sorted(apartamentos_por_bloco.keys()):
        quantidade = len(apartamentos_por_bloco[bloco])
        dados_blocos.append({
            'bloco': f'Bloco {bloco}',
            'quantidade': quantidade,
            'apartamentos': sorted(apartamentos_por_bloco[bloco])
        })
    
    dados_blocos.sort(key=lambda x: x['quantidade'], reverse=True)
    total_apartamentos = sum(d['quantidade'] for d in dados_blocos)
    
    return render(request, 'pedidos/dashboard_completo.html', {
        'ano_selecionado': ano_selecionado,
        'anos_disponiveis': anos_lista,
        'vendas_produtos': vendas_produtos,
        'dados_dias': dados_dias,
        'dados_mensais': dados_mensais,
        'previsoes': previsoes,
        'dados_blocos': dados_blocos,
        'total_apartamentos': total_apartamentos,
    })


# DASHBOARD DE BLOCOS - QUANTIDADE DE APARTAMENTOS ÚNICOS POR BLOCO (TODOS OS ANOS)
def dashboard_blocos(request):
    from datetime import datetime
    from collections import defaultdict
    
    # Buscar todos os pedidos de todos os anos
    pedidos = Pedido.objects.filter(
        data_hora_entrega__isnull=False
    )
    
    # Agrupar apartamentos únicos por bloco
    apartamentos_por_bloco = defaultdict(set)
    
    for pedido in pedidos:
        apartamento = pedido.apartamento.strip()
        if apartamento and len(apartamento) > 0:
            # Pegar a primeira letra (bloco)
            bloco = apartamento[0].upper()
            # Só considerar se for letra (não nome como "Carla")
            if bloco.isalpha() and len(apartamento) > 1 and apartamento[1:].replace(' ', '').isdigit():
                apartamentos_por_bloco[bloco].add(apartamento)
    
    # Converter para lista com contagem
    dados_blocos = []
    for bloco in sorted(apartamentos_por_bloco.keys()):
        quantidade = len(apartamentos_por_bloco[bloco])
        dados_blocos.append({
            'bloco': f'Bloco {bloco}',
            'quantidade': quantidade,
            'apartamentos': sorted(apartamentos_por_bloco[bloco])
        })
    
    # Ordenar por quantidade (maior primeiro)
    dados_blocos.sort(key=lambda x: x['quantidade'], reverse=True)
    
    # Total de apartamentos únicos
    total_apartamentos = sum(d['quantidade'] for d in dados_blocos)
    
    return render(request, 'pedidos/dashboard_blocos.html', {
        'dados_blocos': dados_blocos,
        'total_apartamentos': total_apartamentos,
    })
