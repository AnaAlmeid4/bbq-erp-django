Projeto Django simples para controle de pedidos (churras).

Instruções rápidas para abrir no VS Code e rodar:

1. Abra a pasta no VS Code (`churras_project`)
2. Crie e ative virtualenv:
   - Windows: `python -m venv venv` then `venv\Scripts\activate`
   - Mac/Linux: `python -m venv venv` then `source venv/bin/activate`
3. Instale dependências:
   `pip install -r requirements.txt`
4. Rode migrações:
   `python manage.py migrate`
5. Crie superuser (opcional, para acessar admin):
   `python manage.py createsuperuser`
6. Rode o servidor:
   `python manage.py runserver`
7. Acesse http://127.0.0.1:8000/ para ver a lista de pedidos.

Observações:
- O arquivo `db.sqlite3` não está incluído; ao executar `migrate` um banco será criado.
- Preços dos espetos estão em `pedidos/models.py` (função total). Altere conforme precisar.
