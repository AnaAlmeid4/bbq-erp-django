from django.core.management.base import BaseCommand
from pedidos.models import Produto, EstoqueItem


class Command(BaseCommand):
    help = 'Adiciona o produto Coraçãozinho ao cardápio'

    def handle(self, *args, **options):
        produto, created = Produto.objects.get_or_create(
            slug='coracaozinho',
            defaults={
                'nome': 'Coraçãozinho',
                'preco': 10.00,
                'ordem': 6,
                'ativo': True
            }
        )
        
        if created:
            # Criar estoque para o produto
            EstoqueItem.objects.create(produto=produto, quantidade=20)
            self.stdout.write(
                self.style.SUCCESS(f'✓ Produto "{produto.nome}" criado com sucesso!')
            )
            self.stdout.write(
                self.style.SUCCESS(f'✓ Estoque inicial: 20 unidades')
            )
        else:
            self.stdout.write(
                self.style.WARNING(f'○ Produto "{produto.nome}" já existe.')
            )
            # Verificar se tem estoque
            estoque, estoque_created = EstoqueItem.objects.get_or_create(
                produto=produto,
                defaults={'quantidade': 20}
            )
            if estoque_created:
                self.stdout.write(
                    self.style.SUCCESS(f'✓ Estoque criado: 20 unidades')
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f'○ Estoque já existe: {estoque.quantidade} unidades')
                )

        self.stdout.write(
            self.style.SUCCESS('\n✓ Coraçãozinho adicionado ao cardápio!')
        )
        self.stdout.write(
            self.style.SUCCESS('Ele já aparece automaticamente em:')
        )
        self.stdout.write(self.style.SUCCESS('  • Novo Pedido'))
        self.stdout.write(self.style.SUCCESS('  • Pedidos Pendentes'))
        self.stdout.write(self.style.SUCCESS('  • Dashboard'))
        self.stdout.write(self.style.SUCCESS('  • Relatório'))
        self.stdout.write(self.style.SUCCESS('  • Análise de Custos e Lucros'))
        self.stdout.write(self.style.SUCCESS('  • Estoque (Admin)'))
