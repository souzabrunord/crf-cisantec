import os
import time
import json
import unicodedata
import sqlite3
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

# -----------------------------
# Configurações gerais
# -----------------------------
progress_file = "progresso.json"
db_file = "estabelecimentos.db"

# Configuração do Chrome headless
chrome_options = Options()
chrome_options.add_argument("--headless=new")  # Headless funcional
chrome_options.add_argument("--disable-gpu")
chrome_options.add_argument("--no-sandbox")
chrome_options.add_argument("--disable-dev-shm-usage")
chrome_options.add_argument("--log-level=3")  # reduz logs
chrome_options.add_argument("--disable-logging")
chrome_options.add_argument("--disable-notifications")
service = Service()

driver = webdriver.Chrome(service=service, options=chrome_options)
wait = WebDriverWait(driver, 15)

url = "https://crfpb-sagicon.cisantec.com.br/crf-em-casa/consulta/cadastro/estabelecimento.jsf"
driver.get(url)

# -----------------------------
# Função utilitária para normalizar strings
# -----------------------------
def normalize_text(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn').upper()

# -----------------------------
# Funções de progresso
# -----------------------------
def save_progress(cidade, page_index, row_index):
    with open(progress_file, "w", encoding="utf-8") as f:
        json.dump({
            "cidade": cidade,
            "page_index": page_index,
            "row_index": row_index
        }, f, ensure_ascii=False)

def load_progress():
    if os.path.exists(progress_file):
        with open(progress_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return None

# -----------------------------
# Banco de Dados SQLite
# -----------------------------
conn = sqlite3.connect(db_file)
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS estabelecimentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cidade TEXT,
    nome_fantasia TEXT,
    razao_social TEXT,
    cnpj TEXT,
    inscricao_estadual TEXT,
    endereco TEXT,
    situacao TEXT,
    horarios TEXT,
    responsaveis_tecnicos TEXT
)
""")
conn.commit()

def salvar_estabelecimento(cidade, dados):
    cursor.execute("""
    INSERT INTO estabelecimentos (
        cidade, nome_fantasia, razao_social, cnpj, inscricao_estadual, endereco, situacao, horarios, responsaveis_tecnicos
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        cidade,
        dados.get("fantasia"),
        dados.get("razao_social"),
        dados.get("cnpj"),
        dados.get("inscricao"),
        dados.get("endereco"),
        dados.get("situacao"),
        json.dumps(dados.get("horarios")),
        json.dumps(dados.get("responsaveis_tecnicos"))
    ))
    conn.commit()

# -----------------------------
# Função para selecionar cidade
# -----------------------------
def selecionar_cidade(nome_cidade):
    try:
        cidade_input = wait.until(
            EC.presence_of_element_located((By.ID, "formPesquisaEstab:acForce_input"))
        )
        cidade_input.clear()
        cidade_input.send_keys(nome_cidade)
        time.sleep(1.4)

        # Espera a lista de sugestões
        timeout = time.time() + 10
        while True:
            sugestoes = driver.find_elements(By.CSS_SELECTOR, "ul.ui-autocomplete-items li")
            if sugestoes:
                break
            if time.time() > timeout:
                print(f"Timeout: lista de sugestões não apareceu para {nome_cidade}.")
                return False
            time.sleep(0.2)

        for item in sugestoes:
            span = item.find_element(By.CSS_SELECTOR, "span.ui-autocomplete-query")
            if nome_cidade in span.text.upper():
                item.click()
                time.sleep(1.4)
                break

        # Clica no botão Pesquisar
        search_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//button[span[text()='Pesquisar']]"))
        )
        search_button.click()
        time.sleep(1.4)

        wait.until(EC.presence_of_element_located((By.ID, "formPesquisaEstab:dataTableFrt_data")))
        return True
    except Exception as e:
        print(f"Erro ao selecionar cidade {nome_cidade}: {e}")
        return False

# -----------------------------
# Função para extrair dados de um estabelecimento
# -----------------------------
def extrair_dados():
    dados = {}
    try:
        dados["tipo"] = driver.find_element(By.CSS_SELECTOR, "div.form-group select").get_attribute("value").strip()
        dados["inscricao"] = driver.find_element(By.ID, "formPesquisaEstab:j_idt207").get_attribute("value").strip()
        dados["cnpj"] = driver.find_element(By.ID, "formPesquisaEstab:cnpj").get_attribute("value").strip()
        dados["razao_social"] = driver.find_element(By.ID, "formPesquisaEstab:j_idt210").get_attribute("value").strip()
        dados["fantasia"] = driver.find_element(By.ID, "formPesquisaEstab:j_idt217").get_attribute("value").strip()
        dados["endereco"] = driver.find_element(By.ID, "formPesquisaEstab:j_idt220").get_attribute("value").strip()
        dados["cidade"] = driver.find_element(By.ID, "formPesquisaEstab:j_idt223").get_attribute("value").strip()
        dados["situacao"] = driver.find_element(By.ID, "formPesquisaEstab:j_idt226").get_attribute("value").strip()

        # Horário de funcionamento
        horarios = []
        horario_rows = driver.find_elements(By.CSS_SELECTOR, "#formPesquisaEstab\\:j_idt239_data tr td")
        for td in horario_rows:
            horarios.append(td.text.strip())
        dados["horarios"] = horarios

        # Responsáveis Técnicos
        rts = []
        rt_rows = driver.find_elements(By.CSS_SELECTOR, "#formPesquisaEstab\\:rts_data tr")
        for row in rt_rows:
            cells = row.find_elements(By.TAG_NAME, "td")
            rt_info = {
                "inscricao": cells[1].text.strip() if len(cells) > 1 else "",
                "nome": cells[2].text.strip() if len(cells) > 2 else "",
                "tipo": cells[3].text.strip() if len(cells) > 3 else ""
            }
            rts.append(rt_info)
        dados["responsaveis_tecnicos"] = rts

    except Exception as e:
        print("Erro ao extrair dados:", e)
    return dados

# -----------------------------
# Carrega lista de cidades
# -----------------------------
with open("municipios_paraiba.txt", "r", encoding="utf-8") as f:
    cidades = [normalize_text(linha.strip()) for linha in f if linha.strip()]

# -----------------------------
# Retoma progresso
# -----------------------------
progress = load_progress()
start_city_index = 0
start_row_index = 0
if progress:
    if progress["cidade"] in cidades:
        start_city_index = cidades.index(progress["cidade"])
        start_row_index = progress.get("row_index", 0)
        print(f"Retomando a cidade {progress['cidade']} do row {start_row_index}")

# -----------------------------
# Loop principal por cidade
# -----------------------------
for cidade_index, cidade in enumerate(cidades[start_city_index:], start=start_city_index):
    print(f"\n--- INICIANDO CIDADE: {cidade} ---")  # Aviso ao mudar de cidade
    if not selecionar_cidade(cidade):
        print(f"Falha ao selecionar cidade {cidade}, pulando.")
        continue

    page_index = 0
    start_row_index_inner = start_row_index
    while True:
        rows = driver.find_elements(By.CSS_SELECTOR, "#formPesquisaEstab\\:dataTableFrt_data tr")
        total_rows = len(rows)

        for row_index in range(start_row_index_inner, total_rows):
            for attempt in range(3):  # tenta 3x em caso de stale element
                try:
                    rows = driver.find_elements(By.CSS_SELECTOR, "#formPesquisaEstab\\:dataTableFrt_data tr")
                    row = rows[row_index]
                    link = row.find_element(By.TAG_NAME, "a")
                    link.click()
                    time.sleep(1.4)

                    dados = extrair_dados()
                    salvar_estabelecimento(cidade, dados)
                    save_progress(cidade, page_index, row_index + 1)

                    # Volta para lista
                    search_button = wait.until(
                        EC.element_to_be_clickable((By.XPATH, "//button[span[text()='Pesquisar']]"))
                    )
                    search_button.click()
                    time.sleep(1.4)
                    break  # sai do loop de retry se funcionou
                except Exception as e:
                    print(f"Erro no row {row_index} da cidade {cidade}, tentando novamente ({attempt+1}/3): {e}")
                    time.sleep(1.4)
            else:
                print(f"Falha persistente no row {row_index} da cidade {cidade}, pulando.")

        # Próxima página
        try:
            next_button = driver.find_element(By.CSS_SELECTOR, ".ui-paginator-next")
            if "ui-state-disabled" in next_button.get_attribute("class"):
                break
            next_button.click()
            start_row_index_inner = 0
            page_index += 1
            time.sleep(1.4)
        except:
            break

    start_row_index = 0
    save_progress(cidade, 0, 0)

driver.quit()
conn.close()
print("\nScraping finalizado!")
