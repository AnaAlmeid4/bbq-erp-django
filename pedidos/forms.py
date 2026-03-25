from django import forms
from .models import Pedido, OpcaoExtra, Produto

class PedidoForm(forms.ModelForm):
    class Meta:
        model = Pedido
        fields = [
            'apartamento',
            'carne', 'carne_legume', 'queijinho', 'linguica', 'frango', 'celular'
        ]
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Tornar campos legacy opcionais (para compatibilidade)
        self.fields['carne'].required = False
        self.fields['carne'].initial = 0
        self.fields['carne_legume'].required = False
        self.fields['carne_legume'].initial = 0
        self.fields['queijinho'].required = False
        self.fields['queijinho'].initial = 0
        self.fields['linguica'].required = False
        self.fields['linguica'].initial = 0
        self.fields['frango'].required = False
        self.fields['frango'].initial = 0
        
        # Adicionar campos dinâmicos para cada produto ativo
        produtos = Produto.objects.filter(ativo=True).order_by('ordem')
        for produto in produtos:
            field_name = f'produto_{produto.id}'
            self.fields[field_name] = forms.IntegerField(
                label=produto.nome,
                required=False,
                initial=0,
                min_value=0,
                widget=forms.NumberInput(attrs={
                    'class': 'form-control',
                    'min': '0',
                    'value': '0'
                })
            )
