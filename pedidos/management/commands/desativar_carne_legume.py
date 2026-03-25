from django.core.management.base import BaseCommand
from pedidos.models import Produto

class Command(BaseCommand):
    help = 'Desativa o produto Carne com Legume'

    def handle(self, *args, **options):
        try:
            produto = Produto.objects.get(slug='carne-legume')
            produto.ativo = False
            produto.save()
            self.stdout.write(self.style.SUCCESS(f'Produto "{produto.nome}" desativado com sucesso!'))
        except Produto.DoesNotExist:
            self.stdout.write(self.style.WARNING('Produto "Carne com Legume" não encontrado.'))
