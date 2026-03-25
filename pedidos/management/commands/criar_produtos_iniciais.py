from django.core.management.base import BaseCommand
from pedidos.models import Produto, EstoqueItem


class Command(BaseCommand):
    help = 'Cria os produtos iniciais do sistema'

    def handle(self, *args, **options):
        produtos_iniciais = [
            {'nome': 'Kafta', 'slug': 'kafta', 'preco': 10.00, 'ordem': 1},
            {'nome': 'Carne', 'slug': 'carne', 'preco': 10.00, 'ordem': 2},
            {'nome': 'Carne com Legume', 'slug': 'carne-legume', 'preco': 10.00, 'ordem': 3},
            {'nome': 'Queijinho', 'slug': 'queijinho', 'preco': 9.00, 'ordem': 4},
            {'nome': 'Linguiça', 'slug': 'linguica', 'preco': 9.00, 'ordem': 5},
            {'nome': 'Coraçãozinho', 'slug': 'coracaozinho', 'preco': 10.00, 'ordem': 6},
        ]

        for prod_data in produtos_iniciais:
            produto, created = Produto.objects.get_or_create(
                slug=prod_data['slug'],
                defaults={
                    'nome': prod_data['nome'],
                    'preco': prod_data['preco'],
                    'ordem': prod_data['ordem'],
                    'ativo': True
                }
            )
            
            if created:
                # Criar estoque para o produto
                EstoqueItem.objects.create(produto=produto, quantidade=20)
                self.stdout.write(
                    self.style.SUCCESS(f'✓ Produto "{produto.nome}" criado com sucesso!')
                )
            else:
                self.stdout.write(
                    self.style.WARNING(f'○ Produto "{produto.nome}" já existe.')
                )

        self.stdout.write(
            self.style.SUCCESS('\n✓ Produtos iniciais configurados!')
        )
