import pandas as pd
import matplotlib.pyplot as plt
import sqlite3
import os
from telegram import Update
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, CallbackContext
from fuzzywuzzy import process
from datetime import datetime, timedelta

# ======= CONFIGURAÇÃO =======
# Token do bot via variável de ambiente
TOKEN = os.environ.get("TOKEN")

# Carregar base TACO
taco = pd.read_csv('taco.csv')

# Metas diárias
metas = {
    "kcal": 2100,
    "proteina": 170,
    "carbo": 150,
    "gordura": 70
}

# ======= BANCO DE DADOS =======
conn = sqlite3.connect('historico.db', check_same_thread=False)
cursor = conn.cursor()

# Criar tabela caso não exista
cursor.execute('''
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    data TEXT,
    alimento TEXT,
    quantidade REAL,
    kcal REAL,
    proteina REAL,
    carbo REAL,
    gordura REAL
)
''')
conn.commit()

# ======= FUNÇÕES =======
def buscar_alimento(nome):
    escolhas = taco['Alimento'].tolist()
    melhor_match, score = process.extractOne(nome, escolhas)
    if score >= 70:
        dados = taco[taco['Alimento'] == melhor_match].iloc[0]
        return dados
    else:
        return None

def registrar_alimento(update: Update, context: CallbackContext):
    texto = update.message.text
    user_id = update.message.from_user.id
    hoje = datetime.now().date()

    try:
        qtd, nome = texto.lower().split('g ', 1)
        qtd = float(qtd)
    except:
        update.message.reply_text("Formato inválido. Use: 200g arroz integral")
        return

    alimento = buscar_alimento(nome)
    if alimento is None:
        update.message.reply_text("Alimento não encontrado na base TACO.")
        return

    fator = qtd / 100
    kcal = round(alimento['Energia (kcal)'] * fator, 1)
    proteina = round(alimento['Proteínas (g)'] * fator, 1)
    carbo = round(alimento['Carboidratos (g)'] * fator, 1)
    gordura = round(alimento['Gorduras (g)'] * fator, 1)

    # Salvar no banco de dados
    cursor.execute('''
        INSERT INTO registros (user_id, data, alimento, quantidade, kcal, proteina, carbo, gordura)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, str(hoje), nome, qtd, kcal, proteina, carbo, gordura))
    conn.commit()

    # Total do dia
    cursor.execute('SELECT SUM(kcal), SUM(proteina), SUM(carbo), SUM(gordura) FROM registros WHERE user_id=? AND data=?', (user_id, str(hoje)))
    total_kcal, total_prot, total_carbo, total_gord = cursor.fetchone()

    # Mensagem de registro
    msg = (
        f"Alimento registrado: {qtd}g {nome}\n"
        f"+{kcal} kcal | {proteina}g proteína | {carbo}g carboidrato | {gordura}g gordura\n\n"
        f"Total do dia: {total_kcal} kcal | {total_prot}g proteína | {total_carbo}g carbo | {total_gord}g gordura"
    )

    # Alertas de meta
    if total_kcal >= metas['kcal']:
        msg += f"\n⚠️ Você atingiu ou passou a meta de calorias!"
    if total_prot >= metas['proteina']:
        msg += f"\n💪 Você atingiu ou passou a meta de proteína!"
    if total_carbo >= metas['carbo']:
        msg += f"\n🍞 Você atingiu ou passou a meta de carboidratos!"
    if total_gord >= metas['gordura']:
        msg += f"\n🥑 Você atingiu ou passou a meta de gorduras!"

    update.message.reply_text(msg)

def relatorio_semana(update: Update, context: CallbackContext):
    user_id = update.message.from_user.id
    hoje = datetime.now().date()
    sete_dias = [hoje - timedelta(days=i) for i in range(6, -1, -1)]  # últimos 7 dias

    dias = []
    kcal_list = []
    prot_list = []
    carbo_list = []
    gord_list = []

    for dia in sete_dias:
        cursor.execute('SELECT SUM(kcal), SUM(proteina), SUM(carbo), SUM(gordura) FROM registros WHERE user_id=? AND data=?', (user_id, str(dia)))
        soma = cursor.fetchone()
        total_kcal = soma[0] if soma[0] else 0
        total_prot = soma[1] if soma[1] else 0
        total_carbo = soma[2] if soma[2] else 0
        total_gord = soma[3] if soma[3] else 0

        dias.append(dia.strftime("%a"))
        kcal_list.append(total_kcal)
        prot_list.append(total_prot)
        carbo_list.append(total_carbo)
        gord_list.append(total_gord)

    # Criar gráfico
    plt.figure(figsize=(10,6))
    plt.plot(dias, kcal_list, marker='o', label='Calorias')
    plt.plot(dias, prot_list, marker='o', label='Proteínas')
    plt.plot(dias, carbo_list, marker='o', label='Carboidratos')
    plt.plot(dias, gord_list, marker='o', label='Gorduras')
    plt.axhline(y=metas['kcal'], color='r', linestyle='--', label='Meta kcal')
    plt.axhline(y=metas['proteina'], color='g', linestyle='--', label='Meta proteína')
    plt.axhline(y=metas['carbo'], color='b', linestyle='--', label='Meta carbo')
    plt.axhline(y=metas['gordura'], color='orange', linestyle='--', label='Meta gordura')
    plt.title("Relatório semanal")
    plt.ylabel("Quantidade")
    plt.legend()
    plt.tight_layout()
    plt.savefig("relatorio_semanal.png")
    plt.close()

    # Enviar gráfico
    with open("relatorio_semanal.png", "rb") as f:
        update.message.reply_photo(f)

# ======= CONFIGURAÇÃO DO BOT =======
def main():
    updater = Updater(TOKEN, use_context=True)
    dp = updater.dispatcher

    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, registrar_alimento))
    dp.add_handler(CommandHandler("relatorio", relatorio_semana))

    updater.start_polling()
    updater.idle()

if __name__ == '__main__':
    main()
