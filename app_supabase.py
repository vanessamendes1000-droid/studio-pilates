import streamlit as st
import pg8000.dbapi
import ssl
import tomllib
from pathlib import Path
from PIL import Image
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import unicodedata
import re
import hashlib
import hmac
import secrets
import html

# Pasta onde está o app_supabase.py
PASTA_APP = Path(__file__).resolve().parent

# Arquivo com os dados do Supabase
CAMINHO_SECRETS = PASTA_APP / ".streamlit" / "secrets.toml"

# Lê o secrets.toml diretamente
with open(CAMINHO_SECRETS, "rb") as arquivo:
    dados_secrets = tomllib.load(arquivo)

postgres = dados_secrets["postgres"]


# Conexão segura com o Supabase
CAMINHO_CERTIFICADO = PASTA_APP / "prod-ca-2021.crt"

ssl_context = ssl.create_default_context(
    cafile=str(CAMINHO_CERTIFICADO)
)

ssl_context.verify_flags &= ~ssl.VERIFY_X509_STRICT
def criar_conexao():
    conexao = pg8000.dbapi.connect(
        host=postgres["host"],
        port=int(postgres["port"]),
        database=postgres["dbname"],
        user=postgres["user"],
        password=postgres["password"],
        ssl_context=ssl_context
    )

    conexao.autocommit = True

    return conexao
if "conexao_banco" not in st.session_state:
    st.session_state.conexao_banco = criar_conexao()
conn = st.session_state.conexao_banco

try:
    cursor_teste = conn.cursor()
    cursor_teste.execute("SELECT 1")
    cursor_teste.fetchone()
    cursor_teste.close()

except Exception:
    st.session_state.conexao_banco = criar_conexao()
conn = st.session_state.conexao_banco

class CursorCompat:

    def __init__(self, conexao):
        self.conexao = conexao
        self.cursor = None

    def _novo_cursor(self):
        if self.cursor is not None:
            try:
                self.cursor.close()
            except Exception:
                pass

        self.cursor = self.conexao.cursor()
        return self.cursor

    def _reconectar(self):
        global conn

        try:
            if self.cursor is not None:
                self.cursor.close()
        except Exception:
            pass

        try:
            self.conexao.close()
        except Exception:
            pass

        nova_conexao = criar_conexao()

        st.session_state.conexao_banco = (
            nova_conexao
        )

        conn = nova_conexao
        self.conexao = nova_conexao
        self.cursor = None

    def execute(self, sql, params=None):
        sql = sql.replace("?", "%s")

        # Tenta a consulta normalmente.
        try:
            cursor_atual = self._novo_cursor()

            if params is None:
                return cursor_atual.execute(sql)

            return cursor_atual.execute(
                sql,
                params
            )

        except Exception:
            # Se a conexão/cursor entrou em estado inválido
            # (ex.: portal 34000, conexão fechada, transação
            # quebrada), descarta tudo e tenta uma vez
            # em uma conexão nova.
            self._reconectar()

            cursor_atual = self._novo_cursor()

            if params is None:
                return cursor_atual.execute(sql)

            return cursor_atual.execute(
                sql,
                params
            )

    def fetchone(self):
        if self.cursor is None:
            return None

        return self.cursor.fetchone()

    def fetchall(self):
        if self.cursor is None:
            return []

        return self.cursor.fetchall()

cursor = CursorCompat(conn)

st.set_page_config(
    page_title="Studio de Pilates",
    page_icon="🧘",
    layout="wide",
    initial_sidebar_state="auto"
)
# =========================
# LOGIN
# =========================

cursor.execute("""CREATE TABLE IF NOT EXISTS gestao_usuarios (
    id SERIAL PRIMARY KEY, login TEXT UNIQUE NOT NULL, nome TEXT NOT NULL,
    senha_hash TEXT NOT NULL, perfil TEXT NOT NULL CHECK (perfil IN ('admin','auxiliar','instrutor')),
    ativo BOOLEAN NOT NULL DEFAULT TRUE, versao INTEGER NOT NULL DEFAULT 1,
    instrutor_nome TEXT, criado_em TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
)""")

def hash_senha(senha):
    sal = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', senha.encode(), bytes.fromhex(sal), 600000).hex()
    return sal + ':' + digest

def verificar_senha(senha, registro):
    try:
        sal, esperado = registro.split(':', 1)
        calculado = hashlib.pbkdf2_hmac('sha256', senha.encode(), bytes.fromhex(sal), 600000).hex()
        return hmac.compare_digest(calculado, esperado)
    except (ValueError, AttributeError):
        return False

def usuario_atual():
    uid = st.session_state.get('gestao_uid')
    if not uid:
        return None
    cursor.execute('SELECT id, login, nome, perfil, ativo, versao, instrutor_nome FROM gestao_usuarios WHERE id=?', (uid,))
    u = cursor.fetchone()
    if u and u[4] and u[5] == st.session_state.get('gestao_versao'):
        return u
    return None

usuario = usuario_atual()
st.session_state.logado = bool(usuario)
if not st.session_state.logado:

    st.markdown(
        """
        <style>
        /* Oculta a lateral somente na tela de login */
        [data-testid="stSidebar"] {
            display: none;
        }

        [data-testid="collapsedControl"] {
            display: none;
        }

        .block-container {
            max-width: 1280px;
            padding-top: 1.2rem;
            padding-bottom: 1.2rem;
        }

        .stApp {
            background:
                linear-gradient(135deg, #F8FBFD 0%, #F2F7FA 100%);
        }

        .login-titulo {
            text-align: center;
            color: #123B5B;
            font-size: 2rem;
            font-weight: 800;
            margin-top: 0.3rem;
            margin-bottom: 0.2rem;
        }

        .login-subtitulo {
            text-align: center;
            color: #7A8795;
            font-size: 0.95rem;
            margin-bottom: 1.5rem;
        }

        .login-card {
            background: #FFFFFF;
            border: 1px solid #E8EEF3;
            border-radius: 24px;
            padding: 1.4rem 1.6rem 1.8rem 1.6rem;
            box-shadow: 0 18px 50px rgba(23, 65, 96, 0.08);
        }

        .login-card [data-baseweb="input"] > div {
            border-radius: 12px !important;
            min-height: 48px;
            border: 1px solid #D9E3EA !important;
            background: #FFFFFF !important;
        }

        .login-card [data-baseweb="input"] > div:focus-within {
            border-color: #2D8EB9 !important;
            box-shadow: 0 0 0 3px rgba(45, 142, 185, 0.10) !important;
        }

        .login-card .stButton > button {
            width: 100%;
            min-height: 48px;
            border: none !important;
            border-radius: 12px !important;
            background:
                linear-gradient(135deg, #123B5B 0%, #146C97 100%) !important;
            color: #FFFFFF !important;
            font-weight: 750 !important;
            font-size: 1rem !important;
            box-shadow: 0 8px 20px rgba(18, 59, 91, 0.18);
        }

        .login-card .stButton > button:hover {
            transform: translateY(-1px);
            box-shadow: 0 10px 24px rgba(18, 59, 91, 0.23);
        }

        .login-foto img {
            border-radius: 26px !important;
            min-height: 620px;
            object-fit: cover;
            box-shadow: 0 20px 55px rgba(25, 52, 75, 0.12);
        }

        @media (max-width: 900px) {
            .login-foto {
                display: none;
            }
            [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"]:has(.login-foto) > [data-testid="stColumn"]:last-child {display:none !important;}
            [data-testid="stMainBlockContainer"] [data-testid="stHorizontalBlock"]:has(.login-foto) > [data-testid="stColumn"]:first-child {width:100% !important; flex:1 !important;}
            [data-testid="stMainBlockContainer"] img {max-width:105px !important;}
            input {font-size:16px !important;}

            .block-container {
                max-width: 560px;
                padding-top: 1rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # Carrega a logo diretamente da pasta do programa
    caminho_logo_login = Path(
        "logo_pilates.png"
    )

    logo_login_disponivel = (
        caminho_logo_login.exists()
    )

    col_login, col_foto = st.columns(
        [0.92, 1.08],
        gap="large"
    )

    with col_login:
        st.markdown(
            '<div class="login-card">',
            unsafe_allow_html=True
        )

        if logo_login_disponivel:
            col_logo_1, col_logo_2, col_logo_3 = st.columns(
                [1, 1.25, 1]
            )

            with col_logo_2:
                st.image(
                    str(caminho_logo_login),
                    use_container_width=True
                )

        st.markdown(
            '<div class="login-titulo">'
            'Acesse o sistema'
            '</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="login-subtitulo">'
            'Digite seu usuário e senha para continuar'
            '</div>',
            unsafe_allow_html=True
        )

        usuario_digitado = st.text_input(
            "Usuário",
            placeholder="Digite seu usuário",
            key="login_usuario"
        )

        senha_digitada = st.text_input(
            "Senha",
            type="password",
            placeholder="Digite sua senha",
            key="login_senha"
        )

        if st.button(
            "Entrar",
            use_container_width=True,
            key="botao_entrar"
        ):
            login = usuario_digitado.strip().lower()
            cursor.execute('SELECT id, senha_hash, ativo, versao FROM gestao_usuarios WHERE login=?', (login,))
            conta = cursor.fetchone()
            if not conta:
                cursor.execute('SELECT COUNT(*) FROM gestao_usuarios')
                vazio = cursor.fetchone()[0] == 0
                if vazio and hmac.compare_digest(usuario_digitado.encode(), str(st.secrets['auth']['usuario']).encode()) and hmac.compare_digest(senha_digitada.encode(), str(st.secrets['auth']['senha']).encode()):
                    cursor.execute("INSERT INTO gestao_usuarios (login,nome,senha_hash,perfil) VALUES (?,?,?,'admin') ON CONFLICT (login) DO NOTHING", (login, 'Administrador inicial', hash_senha(senha_digitada)))
                    cursor.execute('SELECT id, senha_hash, ativo, versao FROM gestao_usuarios WHERE login=?', (login,))
                    conta = cursor.fetchone()
            if conta and conta[2] and verificar_senha(senha_digitada, conta[1]):
                conn.close()
                st.session_state.clear()
                st.session_state.gestao_uid = conta[0]
                st.session_state.gestao_versao = conta[3]
                st.rerun()
            else:
                st.error('Usuário ou senha incorretos.')

        st.markdown(
            "</div>",
            unsafe_allow_html=True
        )

    with col_foto:
        st.markdown(
            '<div class="login-foto">',
            unsafe_allow_html=True
        )

        caminho_foto_login = Path(
            "pilates_login_side.png"
        )

        if caminho_foto_login.exists():
            st.image(
                str(caminho_foto_login),
                use_container_width=True
            )
        else:
            st.info(
                "Adicione o arquivo "
                "'pilates_login_side.png' "
                "na pasta do programa."
            )

        st.markdown(
            "</div>",
            unsafe_allow_html=True
        )

    st.stop()
perfil = usuario[3]
if perfil != "instrutor":
    cursor.execute("CREATE TABLE IF NOT EXISTS ausencias_futuras (id SERIAL PRIMARY KEY, aluno_id INTEGER NOT NULL, turma_id INTEGER NOT NULL, data DATE NOT NULL, observacao TEXT, criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(aluno_id,data))")
    # =========================
    # TRANCAMENTOS DE MATRÍCULA
    # =========================
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trancamentos_matricula
        (
            id SERIAL PRIMARY KEY,
            aluno_id INTEGER NOT NULL,
            turma_id INTEGER NOT NULL,
            data_inicio DATE NOT NULL,
            data_fim_prevista DATE,
            garantia_ate DATE NOT NULL,
            vaga_mantida_ate DATE,
            status TEXT NOT NULL DEFAULT 'Ativo',
            data_destrancamento DATE,
            observacao TEXT,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Ao chegar ao fim informado, o aluno volta automaticamente.
    cursor.execute("""
        UPDATE trancamentos_matricula
        SET status = 'Encerrado'
        WHERE status = 'Ativo'
        AND data_fim_prevista IS NOT NULL
        AND data_fim_prevista < CURRENT_DATE
    """)


    # =========================
    # ANTECIPAÇÕES DE AULA
    # =========================
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS antecipacoes_aulas
        (
            id SERIAL PRIMARY KEY,
            aluno_id INTEGER NOT NULL,
            turma_original_id INTEGER NOT NULL,
            data_original DATE NOT NULL,
            turma_antecipada_id INTEGER NOT NULL,
            data_antecipada DATE NOT NULL,
            status TEXT NOT NULL DEFAULT 'Agendada',
            observacao TEXT,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)



st.markdown("""
<style>

/* =========================================================
   VISUAL GERAL — DASHBOARD MODERNO
   ========================================================= */

.stApp {
    background: #F7F8FC;
    color: #25324A;
}

.block-container {
    max-width: 1220px;
    padding-top: 1.8rem;
    padding-bottom: 3rem;
}

/* Cabeçalhos */
h1, h2, h3 {
    color: #252A3A !important;
    letter-spacing: -0.025em;
    font-weight: 750 !important;
}

h1 {
    font-size: 2.15rem !important;
    margin-bottom: 0.25rem !important;
}

h2 {
    font-size: 1.5rem !important;
}

h3 {
    font-size: 1.08rem !important;
}

p, label, .stMarkdown {
    color: #5E677A;
}

/* =========================================================
   MENU LATERAL — AZUL
   ========================================================= */

[data-testid="stSidebar"] {
    background:
        linear-gradient(180deg, #123B5B 0%, #1A527B 55%, #24688F 100%);
    border-right: 1px solid rgba(255,255,255,0.05);
    box-shadow: 4px 0 18px rgba(20, 45, 65, 0.08);
}

[data-testid="stSidebar"] * {
    color: #FFFFFF !important;
}

[data-testid="stSidebar"] .block-container {
    padding-top: 1.1rem;
    padding-left: 0.9rem;
    padding-right: 0.9rem;
}

[data-testid="stSidebar"] img {
    border-radius: 18px;
}

[data-testid="stSidebar"] .stButton > button {
    width: 100%;
    min-height: 44px;
    justify-content: flex-start !important;
    text-align: left !important;
    padding: 0.62rem 0.85rem !important;

    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;

    color: rgba(255,255,255,0.92) !important;
    font-weight: 600 !important;

    box-shadow: none !important;
    transition: all 0.18s ease;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(255,255,255,0.10) !important;
    border-color: rgba(255,255,255,0.10) !important;
    color: #FFFFFF !important;
    transform: translateX(2px);
}

[data-testid="stSidebar"] .stButton > button[kind="primary"] {
    background: rgba(255,255,255,0.16) !important;
    color: #FFFFFF !important;
    border: 1px solid rgba(100, 230, 240, 0.28) !important;
    box-shadow: inset 3px 0 0 #5DE6F0 !important;
}

/* =========================================================
   CARDS / MÉTRICAS
   ========================================================= */

[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #ECEEF4;
    border-radius: 14px;
    padding: 17px 18px 15px 18px;
    box-shadow: 0 5px 18px rgba(42, 52, 72, 0.045);
}

[data-testid="stMetricLabel"] {
    color: #8A90A0 !important;
    font-size: 0.79rem !important;
    font-weight: 650 !important;
}

[data-testid="stMetricValue"] {
    color: #262D3D !important;
    font-size: 1.75rem !important;
    font-weight: 780 !important;
    letter-spacing: -0.035em;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background: #FFFFFF;
    border: 1px solid #ECEEF4 !important;
    border-radius: 14px !important;
    box-shadow: 0 5px 18px rgba(42, 52, 72, 0.04);
}

/* =========================================================
   BOTÕES
   ========================================================= */

.stButton > button,
.stDownloadButton > button {
    min-height: 40px;
    border-radius: 9px !important;
    font-weight: 650 !important;

    background: #FFFFFF !important;
    color: #555E70 !important;

    border: 1px solid #E0E3EA !important;
    box-shadow: none !important;

    transition: all 0.16s ease;
}

.stButton > button:hover,
.stDownloadButton > button:hover {
    border-color: #B9AEF8 !important;
    color: #5B46D8 !important;
    background: #FAF9FF !important;
    transform: translateY(-1px);
}

/* Botão principal */
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #7057E8 0%, #8B6FF4 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    box-shadow: 0 6px 15px rgba(112, 87, 232, 0.20) !important;
}

/* =========================================================
   CAMPOS DE FORMULÁRIO
   ========================================================= */

[data-baseweb="input"] > div,
[data-baseweb="select"] > div,
[data-baseweb="textarea"] textarea {
    background: #FFFFFF !important;
    border: 1px solid #DEE2E9 !important;
    border-radius: 9px !important;
}

[data-baseweb="input"] > div:focus-within,
[data-baseweb="select"] > div:focus-within {
    border-color: #8C79EA !important;
    box-shadow: 0 0 0 3px rgba(140, 121, 234, 0.10) !important;
}

/* =========================================================
   EXPANDERS
   ========================================================= */

[data-testid="stExpander"] {
    background: #FFFFFF;
    border: 1px solid #E9EBF1 !important;
    border-radius: 11px !important;
    overflow: hidden;
    box-shadow: 0 3px 12px rgba(44, 53, 75, 0.035);
}

[data-testid="stExpander"] summary {
    color: #50596C !important;
    font-weight: 650 !important;
}

/* =========================================================
   RADIO / SEÇÕES
   ========================================================= */

[role="radiogroup"] {
    gap: 0.45rem;
}

[role="radiogroup"] label {
    background: #FFFFFF;
    border: 1px solid #E6E8EE;
    border-radius: 9px;
    padding: 0.45rem 0.75rem;
}

/* =========================================================
   ALERTAS
   ========================================================= */

[data-testid="stAlert"] {
    max-width: 820px;
    margin: 14px auto !important;
    padding: 14px 17px !important;
    border-radius: 11px !important;
    border-width: 1px !important;
    box-shadow: 0 4px 15px rgba(45, 55, 75, 0.045);
}

/* =========================================================
   TABELAS
   ========================================================= */

[data-testid="stDataFrame"] {
    background: #FFFFFF;
    border: 1px solid #E8EAF0;
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 4px 14px rgba(45, 55, 75, 0.035);
}

/* =========================================================
   DETALHES
   ========================================================= */

hr {
    border: none;
    border-top: 1px solid #EAECF1;
    margin: 1.5rem 0;
}

.stCaption,
[data-testid="stCaptionContainer"] {
    color: #9298A7 !important;
    font-size: 0.82rem !important;
}

/* Barra de rolagem */
::-webkit-scrollbar {
    width: 8px;
    height: 8px;
}

::-webkit-scrollbar-thumb {
    background: #D0D4DE;
    border-radius: 999px;
}

::-webkit-scrollbar-thumb:hover {
    background: #B6BBC8;
}

/* =========================================================
   LOGIN
   ========================================================= */

[data-testid="stForm"] {
    background: #FFFFFF;
    border: 1px solid #ECEEF4;
    border-radius: 18px;
    padding: 1.4rem;
    box-shadow: 0 12px 35px rgba(44, 53, 75, 0.07);
}


/* =========================================================
   BOTÕES MODERNOS — PADRÃO GLOBAL
   ========================================================= */

.stButton > button,
.stFormSubmitButton > button,
.stDownloadButton > button {
    min-height: 42px !important;
    border-radius: 12px !important;
    padding: 0.56rem 0.88rem !important;
    font-size: 0.87rem !important;
    font-weight: 650 !important;
    background: #FFFFFF !important;
    color: #2F4C63 !important;
    border: 1px solid #D9E4EB !important;
    box-shadow: 0 3px 10px rgba(18, 59, 91, 0.05) !important;
    transition: all 0.16s ease !important;
}

.stButton > button:hover,
.stFormSubmitButton > button:hover,
.stDownloadButton > button:hover {
    background: #F4FBFD !important;
    color: #0F5F88 !important;
    border-color: #75CFE2 !important;
    box-shadow: 0 6px 16px rgba(18, 59, 91, 0.09) !important;
    transform: translateY(-1px);
}

.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {
    background: linear-gradient(135deg, #174E73 0%, #277DA7 100%) !important;
    color: #FFFFFF !important;
    border-color: transparent !important;
    box-shadow: 0 7px 18px rgba(23, 78, 115, 0.18) !important;
}

.stButton > button:disabled,
.stFormSubmitButton > button:disabled,
.stDownloadButton > button:disabled {
    opacity: 0.48 !important;
    transform: none !important;
}

/* =========================================================
   ABAS COM APARÊNCIA DE BOTÕES
   ========================================================= */

.stTabs [data-baseweb="tab-list"] {
    gap: 0.55rem !important;
    border-bottom: none !important;
    flex-wrap: wrap !important;
    margin-bottom: 1rem !important;
}

.stTabs [data-baseweb="tab"] {
    height: 42px !important;
    padding: 0.55rem 0.85rem !important;
    background: #FFFFFF !important;
    border: 1px solid #DCE5EB !important;
    border-radius: 12px !important;
    color: #496174 !important;
    font-size: 0.86rem !important;
    font-weight: 650 !important;
    box-shadow: 0 3px 9px rgba(18, 59, 91, 0.04) !important;
    transition: all 0.16s ease !important;
}

.stTabs [data-baseweb="tab"]:hover {
    background: #F4FBFD !important;
    border-color: #83D3E4 !important;
    color: #0F5F88 !important;
}

.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, #174E73 0%, #277DA7 100%) !important;
    border-color: transparent !important;
    color: #FFFFFF !important;
    box-shadow: 0 7px 18px rgba(23, 78, 115, 0.16) !important;
}

.stTabs [aria-selected="true"] p,
.stTabs [aria-selected="true"] span {
    color: #FFFFFF !important;
}

.stTabs [data-baseweb="tab-highlight"] {
    display: none !important;
}

/* =========================================================
   BOTÕES EM CARDS E EXPANDERS
   ========================================================= */

[data-testid="stExpander"] .stButton > button,
[data-testid="stVerticalBlockBorderWrapper"] .stButton > button {
    min-height: 40px !important;
    font-size: 0.83rem !important;
}

/* =========================================================
   RADIO COM APARÊNCIA DE BOTÃO
   ========================================================= */

[role="radiogroup"] {
    gap: 0.45rem !important;
    flex-wrap: wrap !important;
}

[role="radiogroup"] label {
    background: #FFFFFF !important;
    border: 1px solid #DCE5EB !important;
    border-radius: 11px !important;
    padding: 0.5rem 0.72rem !important;
    font-size: 0.85rem !important;
    box-shadow: 0 2px 7px rgba(18, 59, 91, 0.035);
}

[role="radiogroup"] label:has(input:checked) {
    background: #EAF6FA !important;
    border-color: #64C6DB !important;
    color: #0F5F88 !important;
}

@media (max-width: 700px) {
    .stButton > button,
    .stFormSubmitButton > button,
    .stDownloadButton > button,
    .stTabs [data-baseweb="tab"] {
        font-size: 0.81rem !important;
        min-height: 40px !important;
    }
}


/* Nomes clicáveis / atalhos para histórico */
button[kind="secondary"]:has(p:first-child) {
    text-align: left;
}


/* Turmas por dias — visual mais arredondado */
[data-testid="stExpander"] summary {
    min-height: 46px !important;
    border-radius: 14px !important;
    padding-left: 0.85rem !important;
}

[data-testid="stExpander"] summary p {
    font-size: 0.88rem !important;
    font-weight: 650 !important;
    color: #40566A !important;
}


/* Interface responsiva: não altera o painel de computador. */
.st-key-mobile_header, .st-key-mobile_bottom, .st-key-mobile_shortcuts {display:none !important;}
@media (max-width: 767px) {
 .st-key-mobile_header, .st-key-mobile_bottom, .st-key-mobile_shortcuts {display:flex !important;}
 [data-testid="stMainBlockContainer"], .block-container {padding: 4rem 0.8rem 7rem !important; max-width:100% !important;}
 [data-testid="stSidebar"] {max-width: min(80vw, 290px) !important;}
 [data-testid="stSidebar"] img {max-width:72px !important;}
 [data-testid="stSidebar"] .stButton > button {min-height:40px !important; padding:0.35rem !important;}
 [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:0.45rem !important;}
 h1 {font-size:1.45rem !important;} h2 {font-size:1.15rem !important;}
 [data-testid="stMetric"] {padding:0.6rem !important; box-shadow:none;}
 [data-testid="stMetricValue"] {font-size:1.25rem !important;}
 [data-testid="stAlert"] {margin:0.25rem 0 !important; padding:0.5rem !important;}
 .stTabs [data-baseweb="tab-list"] {gap:0.25rem !important; flex-wrap:wrap !important;}
 .stTabs [data-baseweb="tab"] {white-space:normal; height:auto !important; min-height:42px !important;}
 .st-key-mobile_header {background:#123B5B; border-radius:14px; padding:0.6rem; color:white;}
 .st-key-mobile_header p {color:white !important;}
 .st-key-mobile_header img {max-width:44px !important;}
 .st-key-mobile_bottom {position:fixed; bottom:0; left:0; right:0; z-index:50; background:#123B5B; padding:0.35rem 0.5rem calc(0.35rem + env(safe-area-inset-bottom)); box-shadow:0 -3px 12px #123b5b22;}
 .st-key-mobile_bottom [data-testid="stHorizontalBlock"], .st-key-mobile_shortcuts [data-testid="stHorizontalBlock"], .st-key-mobile_header [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:0.35rem !important;}
 .st-key-mobile_bottom [data-testid="stColumn"], .st-key-mobile_shortcuts [data-testid="stColumn"], .st-key-mobile_header [data-testid="stColumn"] {min-width:0 !important; width:0 !important; flex:1 1 0 !important;}
 .st-key-mobile_bottom button {padding:0.3rem 0.1rem !important; min-height:48px !important; font-size:0.72rem !important;}
 .st-key-mobile_shortcuts button {min-height:58px !important; white-space:normal;}
 [data-testid="stTable"] {overflow-x:auto;}
 input, textarea {font-size:16px !important;}
}


@media (max-width: 767px) {
 .st-key-mobile_header {padding:.5rem .65rem !important; gap:0 !important;}
 .st-key-mobile_header [data-testid="stColumn"]:first-child {flex:0 0 44px !important;}
 .st-key-mobile_header [data-testid="stCaptionContainer"] p {color:#d3e5ef !important; font-size:.7rem !important;}
 .st-key-mobile_shortcuts button {min-height:56px !important; padding:.3rem .15rem !important; font-size:.72rem !important; line-height:1.15 !important;}
 .st-key-mobile_shortcuts [data-testid="stVerticalBlock"] {gap:.35rem !important;}
 .st-key-mobile_bottom {bottom:0 !important; z-index:99999 !important; padding:.25rem .35rem calc(.25rem + env(safe-area-inset-bottom)) !important;}
 .st-key-mobile_bottom button {min-height:44px !important; background:transparent !important; border:0 !important; box-shadow:none !important; color:white !important; font-size:.67rem !important;}
 .st-key-mobile_bottom button p {color:white !important; font-size:.67rem !important;}
 .st-key-mobile_bottom button[kind="primary"] {background:#347398 !important;}
 .st-key-resumo_presencas_mobile [data-testid="stHorizontalBlock"] {flex-wrap:nowrap !important; gap:.3rem !important;}
 .st-key-resumo_presencas_mobile [data-testid="stColumn"] {min-width:0 !important; width:0 !important; flex:1 1 0 !important;}
 .st-key-resumo_presencas_mobile [data-testid="stMetric"] {padding:.4rem !important; min-height:76px;}
 .st-key-resumo_presencas_mobile [data-testid="stMetricLabel"] p {font-size:.65rem !important; white-space:normal !important; overflow-wrap:anywhere;}
 .st-key-resumo_presencas_mobile [data-testid="stMetricValue"] {font-size:1.15rem !important;}
 .st-key-seletor_presencas_mobile [role="radiogroup"] {display:grid !important; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.35rem !important;}
 .st-key-seletor_presencas_mobile [role="radiogroup"] label {margin:0 !important; min-width:0; padding:.4rem !important;}
 .st-key-seletor_presencas_mobile [role="radiogroup"] label p {font-size:.72rem !important;}
}
</style>
""", unsafe_allow_html=True)
logo = Image.open("logo_pilates.png")

col1, col2, col3 = st.sidebar.columns([1, 2, 1])

with col2:
    st.image(
        logo,
        width=150
    )

st.sidebar.markdown(
    """
    <div style="
        text-align: center;
        color: white;
        font-size: 21px;
        font-weight: 700;
        margin-top: -5px;
    ">
        Studio de Pilates
    </div>

    <div style="
        text-align: center;
        color: rgba(255,255,255,0.65);
        font-size: 12px;
        margin-bottom: 22px;
    ">
        Sistema de Gestão
    </div>
    """,
    unsafe_allow_html=True
)
# Calendário único de fechamento: dias avulsos legados + períodos inclusivos.
# A tabela de períodos não modifica os registros antigos de dias_sem_aula.
if not st.session_state.get("schema_periodos_sem_aula_v1"):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS periodos_sem_aula (
            id SERIAL PRIMARY KEY,
            data_inicio DATE NOT NULL,
            data_fim DATE NOT NULL,
            motivo TEXT NOT NULL,
            observacao TEXT,
            criado_em TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
            CHECK (data_fim >= data_inicio),
            UNIQUE (data_inicio, data_fim)
        )
    """)
    st.session_state["schema_periodos_sem_aula_v1"] = True

def converter_data_calendario(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor)[:10])

def datas_do_periodo(inicio, fim):
    if fim < inicio:
        return set()
    return {inicio + timedelta(days=i) for i in range((fim - inicio).days + 1)}

_calendario_sem_aula_run = None

def calendario_sem_aula():
    """Datas efetivamente fechadas, sem contar duas vezes as sobreposições."""
    global _calendario_sem_aula_run
    if _calendario_sem_aula_run is None:
        cursor.execute("SELECT data FROM dias_sem_aula")
        dias_avulsos = cursor.fetchall()
        cursor.execute("SELECT data_inicio, data_fim FROM periodos_sem_aula")
        periodos = cursor.fetchall()
        fechados = set()
        for (valor,) in dias_avulsos:
            try:
                fechados.add(converter_data_calendario(valor))
            except (ValueError, TypeError):
                continue
        for inicio, fim in periodos:
            fechados.update(datas_do_periodo(converter_data_calendario(inicio), converter_data_calendario(fim)))
        _calendario_sem_aula_run = fechados
    return _calendario_sem_aula_run

_antecipacoes_realizadas_run = None

def antecipacoes_realizadas_no_fechamento(aluno_id, dias_fechados):
    """Aula cujo dia original foi fechado, mas cuja antecipação já foi feita.
    Vale só para o próprio aluno; não reabre a turma/data no calendário.
    """
    global _antecipacoes_realizadas_run
    if not dias_fechados:
        return set()
    if _antecipacoes_realizadas_run is None:
        cursor.execute("""
            SELECT aluno_id, data_original, data_antecipada
            FROM antecipacoes_aulas
            WHERE status = 'Realizada'
        """)
        por_aluno = {}
        hoje_local = datetime.now(ZoneInfo("America/Bahia")).date()
        for aid, dia_original, dia_realizado in cursor.fetchall():
            original = converter_data_calendario(dia_original)
            realizado = converter_data_calendario(dia_realizado)
            if realizado < original and realizado <= hoje_local:
                por_aluno.setdefault(aid, set()).add((original, realizado))
        _antecipacoes_realizadas_run = por_aluno
    return {original for original, realizado in _antecipacoes_realizadas_run.get(aluno_id, set())
            if original in dias_fechados and realizado not in dias_fechados}


def conflitos_fechamento(inicio, fim, novas_datas):
    """Não cancela agendamentos, não apaga presenças nem altera pagamentos."""
    if not novas_datas:
        return []
    parametros = (str(inicio), str(fim))
    conflitos = []
    consultas = [
        ("Chamada registrada", """SELECT p.data, a.nome, p.status
            FROM presencas p LEFT JOIN alunos a ON a.id=p.aluno_id
            WHERE p.data BETWEEN ? AND ?"""),
        ("Reposição", """SELECT r.data_reposicao, a.nome, r.status
            FROM reposicoes r LEFT JOIN alunos a ON a.id=r.aluno_id
            WHERE r.data_reposicao BETWEEN ? AND ? AND r.status IN ('Agendada','Realizada')"""),
        ("Aula original de antecipação", """SELECT aa.data_original, a.nome, aa.status
            FROM antecipacoes_aulas aa LEFT JOIN alunos a ON a.id=aa.aluno_id
            WHERE aa.data_original BETWEEN ? AND ? AND aa.status = 'Agendada'"""),
        ("Horário antecipado", """SELECT aa.data_antecipada, a.nome, aa.status
            FROM antecipacoes_aulas aa LEFT JOIN alunos a ON a.id=aa.aluno_id
            WHERE aa.data_antecipada BETWEEN ? AND ? AND aa.status IN ('Agendada','Realizada')"""),
        ("Ausência futura", """SELECT af.data, a.nome, 'Registrada'
            FROM ausencias_futuras af LEFT JOIN alunos a ON a.id=af.aluno_id
            WHERE af.data BETWEEN ? AND ?"""),
    ]
    for tipo, sql in consultas:
        cursor.execute(sql, parametros)
        for dia, aluno, situacao in cursor.fetchall():
            dia = converter_data_calendario(dia)
            if dia in novas_datas:
                conflitos.append((dia, tipo, aluno or "Aluno não identificado", situacao))
    return sorted(conflitos, key=lambda item: (item[0], item[1], item[2]))

def validar_fechamento(inicio, fim, motivo, periodo_id=None, avulso=False):
    if fim < inicio:
        st.error("A data final precisa ser igual ou posterior à data inicial.")
        return False
    if (fim - inicio).days > 365:
        st.error("Cadastre no máximo 366 dias por período.")
        return False
    if not motivo.strip():
        st.error("Informe o motivo do fechamento.")
        return False
    if avulso and inicio in calendario_sem_aula():
        st.info("Esta data já está cadastrada como dia sem aula.")
        return False
    if not avulso:
        if periodo_id is None:
            cursor.execute("SELECT id FROM periodos_sem_aula WHERE data_inicio <= ? AND data_fim >= ?", (str(fim), str(inicio)))
        else:
            cursor.execute("SELECT id FROM periodos_sem_aula WHERE data_inicio <= ? AND data_fim >= ? AND id <> ?", (str(fim), str(inicio), periodo_id))
        if cursor.fetchone():
            st.warning("Já existe um período que coincide com essas datas. Edite o período cadastrado em vez de duplicá-lo.")
            return False
    novas_datas = datas_do_periodo(inicio, fim) - calendario_sem_aula()
    try:
        conflitos = conflitos_fechamento(inicio, fim, novas_datas)
    except (pg8000.dbapi.Error, ValueError, TypeError):
        st.error("Não foi possível verificar os agendamentos. Nenhum fechamento foi salvo. Tente novamente.")
        return False
    if conflitos:
        st.warning("Há registros nas datas que seriam bloqueadas. Confira e regularize os agendamentos/ausências antes de fechar. Nenhum registro foi alterado.")
        for dia, tipo, aluno, situacao in conflitos:
            st.write(f"{dia:%d/%m/%Y} · {tipo} · {aluno} · {situacao}")
        return False
    return True


def obter_dias_semana(texto_dias):
    if not texto_dias:
        return []

    texto = unicodedata.normalize(
        "NFKD", texto_dias
    ).encode(
        "ASCII", "ignore"
    ).decode().lower()

    mapa = {
        "segunda": 0,
        "seg": 0,
        "terca": 1,
        "ter": 1,
        "quarta": 2,
        "qua": 2,
        "quinta": 3,
        "qui": 3,
        "sexta": 4,
        "sex": 4,
        "sabado": 5,
        "sab": 5,
        "domingo": 6,
        "dom": 6
    }

    dias_encontrados = set()

    for nome, numero in mapa.items():
        if nome in texto:
            dias_encontrados.add(numero)

    return sorted(dias_encontrados)


def extrair_hora_turma(texto_horario):
    """Converte horários como 06:00, 06h, 6h30 em (hora, minuto)."""
    if not texto_horario:
        return None

    texto = str(texto_horario).strip().lower()
    resultado = re.search(
        r"(\d{1,2})(?:\s*[:h]\s*(\d{1,2}))?",
        texto
    )

    if not resultado:
        return None

    hora = int(resultado.group(1))
    minuto = int(resultado.group(2) or 0)

    if hora > 23 or minuto > 59:
        return None

    return hora, minuto


def calcular_antecedencia_aula(data_aula, horario_turma):
    horario = extrair_hora_turma(horario_turma)

    if horario is None:
        return None

    agora_bahia = datetime.now(
        ZoneInfo("America/Bahia")
    )

    data_hora_aula = datetime(
        data_aula.year,
        data_aula.month,
        data_aula.day,
        horario[0],
        horario[1],
        tzinfo=ZoneInfo("America/Bahia")
    )

    return data_hora_aula - agora_bahia


def mostrar_cancelamento_ausencia(aid, aluno_id, turma_id, dia, origem):
    cursor.execute("""SELECT COUNT(*) FROM reposicoes WHERE turma_reposicao_id=? AND data_reposicao=? AND status IN ('Agendada','Realizada')""", (turma_id, str(dia)))
    ocupadas = cursor.fetchone()[0]
    cursor.execute("""SELECT COUNT(*) FROM antecipacoes_aulas WHERE turma_antecipada_id=? AND data_antecipada=? AND status IN ('Agendada','Realizada')""", (turma_id, str(dia)))
    ocupadas += cursor.fetchone()[0]
    cursor.execute("""SELECT status FROM reposicoes WHERE aluno_id=? AND data_falta=? AND status IN ('Agendada','Realizada')""", (aluno_id, str(dia)))
    creditos = [r[0] for r in cursor.fetchall()]
    if 'Realizada' in creditos:
        st.warning("Existe reposição realizada para esta ausência. Confira o histórico antes de cancelar.")
        return
    confirmado = True
    if ocupadas or 'Agendada' in creditos:
        st.warning("Há reposições/antecipações na turma ou crédito agendado para esta falta. Confira a capacidade e os agendamentos antes de cancelar.")
        confirmado = st.checkbox("Conferi os agendamentos e confirmo o cancelamento", key=f"conf_af_{origem}_{aid}")
    if st.button("Cancelar ausência e restaurar vaga", key=f"cancel_af_{origem}_{aid}", disabled=not confirmado):
        cursor.execute("""
            WITH removida AS (
                DELETE FROM ausencias_futuras af WHERE af.id=?
                AND NOT EXISTS (SELECT 1 FROM reposicoes r WHERE r.aluno_id=af.aluno_id AND r.data_falta=af.data AND r.status='Realizada')
                RETURNING aluno_id, data
            )
            DELETE FROM reposicoes r USING removida af
            WHERE r.aluno_id=af.aluno_id AND r.data_falta=af.data
            AND r.status IN ('Pendente','Agendada')
            AND r.observacao LIKE 'Gerada por ausência futura%'
        """, (aid,))
        st.rerun()


def mostrar_cancelamento_antecipacao(aid, aluno_id, turma_original, dia_original, turma_destino, dia_destino, origem):
    cursor.execute("""SELECT status FROM presencas WHERE aluno_id=? AND turma_id=? AND data=?""", (aluno_id, turma_destino, str(dia_destino)))
    registros = cursor.fetchall()
    if registros:
        st.warning("Existe registro na chamada do horário antecipado. Confira e corrija a chamada antes de cancelar; nenhuma presença será apagada automaticamente.")
        return
    cursor.execute("""SELECT COUNT(*) FROM reposicoes WHERE turma_reposicao_id=? AND data_reposicao=? AND status IN ('Agendada','Realizada')""", (turma_original, str(dia_original)))
    conflitos = cursor.fetchone()[0]
    cursor.execute("""SELECT COUNT(*) FROM antecipacoes_aulas WHERE turma_antecipada_id=? AND data_antecipada=? AND id<>? AND status IN ('Agendada','Realizada')""", (turma_original, str(dia_original), aid))
    conflitos += cursor.fetchone()[0]
    if conflitos:
        st.warning("Há encaixes na turma original. Confira a capacidade antes de restaurar a vaga.")
    confirma = st.checkbox("Confirmo o retorno à turma original e conferi os agendamentos", key=f"conf_ant_{origem}_{aid}")
    if st.button("Cancelar antecipação e restaurar vaga", key=f"cancel_ant_{origem}_{aid}", disabled=not confirma):
        cursor.execute("""UPDATE antecipacoes_aulas aa SET status='Cancelada'
            WHERE aa.id=? AND aa.status IN ('Agendada','Realizada')
            AND NOT EXISTS (SELECT 1 FROM presencas p WHERE p.aluno_id=aa.aluno_id AND p.turma_id=aa.turma_antecipada_id AND p.data=aa.data_antecipada)
            RETURNING aa.id""", (aid,))
        if cursor.fetchone():
            st.rerun()
        else:
            st.warning("Não foi possível cancelar. O registro pode ter sido alterado ou a presença lançada.")


def calcular_data_renovacao(
    data_inicio,
    texto_dias,
    quantidade_aulas,
    dias_sem_aula,
    antecipadas_realizadas=()
):
    dias_turma = obter_dias_semana(texto_dias)
    if not dias_turma:
        return None
    data_atual = data_inicio
    aulas_contadas = 0
    while True:
        if data_atual.weekday() in dias_turma:
            aberta = data_atual not in dias_sem_aula
            if aulas_contadas >= quantidade_aulas:
                if aberta:
                    return data_atual
            elif aberta or data_atual in antecipadas_realizadas:
                aulas_contadas += 1
        data_atual += timedelta(days=1)

def calcular_fim_ciclo(
    data_inicio,
    texto_dias,
    quantidade_aulas,
    dias_sem_aula,
    antecipadas_realizadas=()
):
    dias_turma = obter_dias_semana(texto_dias)
    if not dias_turma:
        return None
    data_atual = data_inicio
    aulas_contadas = 0
    while True:
        if (
            data_atual.weekday() in dias_turma
            and (data_atual not in dias_sem_aula or data_atual in antecipadas_realizadas)
        ):
            aulas_contadas += 1
            if aulas_contadas == quantidade_aulas:
                return data_atual
        data_atual += timedelta(days=1)
# =========================
# MENU LATERAL COM BOTÕES
# =========================

if "menu_ativo" not in st.session_state:
    st.session_state.menu_ativo = "🏠 Início"

opcoes_menu = [
    "🏠 Início",
    "📝 Anotações",
    "👥 Alunos",
    "📅 Turmas",
    "✅ Presenças",
    "💰 Financeiro",
    "🩺 Fisioterapia",
    "💸 Despesas",
    "👨‍🏫 Instrutores",
    "📆 Dias sem aula",
    "📊 Relatórios"
]

if perfil == 'admin':
    opcoes_menu.append('⚙️ Gerenciar usuários')
elif perfil == 'instrutor':
    opcoes_menu = ['🏠 Início','📝 Anotações','📅 Turmas','✅ Presenças','📋 Boletim do instrutor']
if st.session_state.menu_ativo not in opcoes_menu:
    st.session_state.menu_ativo = '🏠 Início'
st.sidebar.caption(f'{usuario[2]} · {perfil}')
if st.sidebar.button('Sair', key='gestao_sair'):
    conn.close()
    st.session_state.clear()
    st.rerun()

def trocar_menu(opcao):
    if opcao in opcoes_menu:
        st.session_state.menu_ativo = opcao


for opcao in opcoes_menu:

    if opcao == st.session_state.menu_ativo:
        tipo_botao = "primary"
    else:
        tipo_botao = "secondary"

    st.sidebar.button(
        opcao,
        key=f"menu_{opcao}",
        use_container_width=True,
        type=tipo_botao,
        on_click=trocar_menu,
        args=(opcao,)
    )        
st.sidebar.divider()

menu = st.session_state.menu_ativo

# Navegação mobile usa a mesma lista autorizada do menu lateral.
def navegar_mobile(destino):
    if destino in opcoes_menu:
        trocar_menu(destino)
        st.session_state["mobile_mais_aberto"] = False

def abrir_mais_mobile():
    st.session_state["mobile_mais_aberto"] = not st.session_state.get("mobile_mais_aberto", False)

with st.container(key="mobile_header"):
    marca, texto_marca = st.columns([1, 4], gap="small")
    marca.image(logo, width=42)
    with texto_marca:
        st.markdown("**Studio de Pilates**")
        st.caption(f"{usuario[2]} · {perfil}")

with st.container(key="mobile_bottom"):
    nav = st.columns(4, gap="small")
    for i, (rotulo, destino) in enumerate([
        ("🏠 Início", "🏠 Início"), ("✅ Presenças", "✅ Presenças"),
        ("📝 Recados", "📝 Anotações")
    ]):
        if destino in opcoes_menu:
            nav[i].button(rotulo, key=f"mobile_nav_{i}", use_container_width=True,
                          on_click=navegar_mobile, args=(destino,),
                          type="primary" if menu == destino else "secondary")
    nav[3].button("☰ Mais", key="mobile_nav_mais", use_container_width=True, on_click=abrir_mais_mobile)

if menu == "🏠 Início" or st.session_state.get("mobile_mais_aberto", False):
    with st.container(key="mobile_shortcuts"):
        st.markdown("**Acesso rápido**")
        atalhos = [o for o in opcoes_menu if o != "🏠 Início"]
        for i in range(0, len(atalhos), 3):
            linha = st.columns(3, gap="small")
            for j, destino in enumerate(atalhos[i:i+3]):
                linha[j].button(destino, key=f"mobile_atalho_{i+j}", use_container_width=True,
                               on_click=navegar_mobile, args=(destino,))
        if st.button("Sair da conta", key="mobile_sair", use_container_width=True):
            conn.close()
            st.session_state.clear()
            st.rerun()

# =========================
# ATALHO GLOBAL PARA O HISTÓRICO DO ALUNO
# =========================
def abrir_historico_aluno(aluno_id):
    st.session_state[
        "historico_aluno_direto_id"
    ] = int(aluno_id)

    st.session_state.menu_ativo = "👥 Alunos"

    st.rerun()


if menu == "🔄 Reposições":
    st.session_state.menu_ativo = "✅ Presenças"
    menu = "✅ Presenças"

# =========================
# CONFERÊNCIA DOS BOLETINS DO INSTRUTOR
# =========================
TAREFAS_BOLETIM = (
    "Conferir todas as chamadas do dia",
    "Conferir os boletins físicos",
    "Fotografar os boletins preenchidos",
    "Grampear e arquivar as folhas"
)


def instrutor_jose_mario(nome):
    normal = unicodedata.normalize("NFKD", str(nome or ""))
    normal = normal.encode("ASCII", "ignore").decode().lower()
    return bool(re.search(r"\bjose\s+mario\b", normal))


def preparar_boletins():
    hoje_b = datetime.now(ZoneInfo("America/Bahia")).date()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS controle_boletim_jm_inicio (
            id INTEGER PRIMARY KEY,
            data_inicio DATE NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conferencias_boletim_jm (
            data_boletim DATE PRIMARY KEY,
            chamadas BOOLEAN NOT NULL DEFAULT FALSE,
            folhas BOOLEAN NOT NULL DEFAULT FALSE,
            fotos BOOLEAN NOT NULL DEFAULT FALSE,
            arquivo BOOLEAN NOT NULL DEFAULT FALSE,
            atualizado_em TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        INSERT INTO controle_boletim_jm_inicio (id, data_inicio)
        VALUES (1, ?) ON CONFLICT (id) DO NOTHING
    """, (hoje_b,))
    cursor.execute("SELECT data_inicio FROM controle_boletim_jm_inicio WHERE id = 1")
    inicio_b = cursor.fetchone()[0]
    cursor.execute("SELECT dias, instrutor FROM turmas")
    dias_jm = set()
    for dias, nome in cursor.fetchall():
        if instrutor_jose_mario(nome):
            dias_jm.update(obter_dias_semana(dias))
    fechados = {d.isoformat() for d in calendario_sem_aula()}
    cursor.execute("SELECT DISTINCT data, instrutor_aula FROM presencas WHERE data >= ? AND data <= ?", (str(inicio_b), str(hoje_b)))
    dias_dados = {str(r[0])[:10] for r in cursor.fetchall() if instrutor_jose_mario(r[1])}
    cursor.execute("SELECT data_boletim FROM conferencias_boletim_jm")
    existentes = {str(r[0])[:10] for r in cursor.fetchall()}
    dia_b = inicio_b
    while dia_b <= hoje_b:
        chave = dia_b.isoformat()
        if chave not in existentes and (chave in dias_dados or (dia_b.weekday() in dias_jm and chave not in fechados)):
            cursor.execute("INSERT INTO conferencias_boletim_jm (data_boletim) VALUES (?) ON CONFLICT (data_boletim) DO NOTHING", (dia_b,))
        dia_b += timedelta(days=1)
    return hoje_b


def salvar_tarefa_boletim(data_b, campo, chave):
    u = usuario_atual()
    if not u or u[3] == "instrutor":
        return
    # Somente nomes de colunas definidos pelo aplicativo.
    if campo not in ("chamadas", "folhas", "fotos", "arquivo"):
        return
    cursor.execute(f"UPDATE conferencias_boletim_jm SET {campo} = ?, atualizado_em = CURRENT_TIMESTAMP WHERE data_boletim = ?", (bool(st.session_state[chave]), data_b))


def mostrar_boletins_inicio():
    hoje_b = preparar_boletins()
    cursor.execute("""
        SELECT data_boletim, chamadas, folhas, fotos, arquivo
        FROM conferencias_boletim_jm
        WHERE NOT (chamadas AND folhas AND fotos AND arquivo)
        ORDER BY data_boletim DESC
    """)
    pendencias = [r for r in cursor.fetchall() if converter_data_calendario(r[0]) not in calendario_sem_aula()]
    resumo_boletim = (
        f"📋 Boletim José Mário · {len(pendencias)} dia(s) pendente(s)"
        if pendencias else "📋 Boletim José Mário · Em dia"
    )
    with st.expander(resumo_boletim, expanded=False):
        if not pendencias:
            st.caption("Nenhuma conferência pendente.")
        else:
            for registro in pendencias:
                dia_b = registro[0]
                feitos = sum(bool(v) for v in registro[1:])
                with st.expander(f"{dia_b.strftime('%d/%m/%Y')} • {feitos}/4 tarefas", expanded=False):
                    for i, campo in enumerate(("chamadas", "folhas", "fotos", "arquivo")):
                        chave = f"boletim_jm_{dia_b.isoformat()}_{campo}"
                        if chave not in st.session_state:
                            st.session_state[chave] = bool(registro[i+1])
                        st.checkbox(TAREFAS_BOLETIM[i], key=chave, on_change=salvar_tarefa_boletim, args=(dia_b, campo, chave))
        with st.expander("Conferências concluídas"):
            cursor.execute("""
                SELECT data_boletim FROM conferencias_boletim_jm
                WHERE chamadas AND folhas AND fotos AND arquivo
                ORDER BY data_boletim DESC LIMIT 60
            """)
            concluidas = cursor.fetchall()
            if not concluidas:
                st.caption("Nenhuma conferência concluída ainda.")
            for (dia_b,) in concluidas:
                st.caption(f"✅ {dia_b.strftime('%d/%m/%Y')} — conferido e arquivado")


# Controle explícito de conclusão, independente da composição atual da turma.
if perfil != "instrutor":
    if not st.session_state.get("schema_chamadas_finalizacao_v1"):
        cursor.execute("""CREATE TABLE IF NOT EXISTS chamadas_finalizacao (
            turma_id INTEGER NOT NULL, data DATE NOT NULL,
            finalizada BOOLEAN NOT NULL DEFAULT FALSE,
            usuario_nome TEXT, finalizada_em TIMESTAMPTZ,
            PRIMARY KEY (turma_id, data))""")
        st.session_state["schema_chamadas_finalizacao_v1"] = True

def finalizacoes_periodo(inicio, fim):
    cursor.execute("SELECT turma_id, data, finalizada, usuario_nome, finalizada_em FROM chamadas_finalizacao WHERE data BETWEEN ? AND ?", (str(inicio), str(fim)))
    resultado = {(r[0], str(r[1])[:10]): r[2:] for r in cursor.fetchall()}
    # Compatibilidade com chamadas anteriores ao controle explícito.
    # Não altera presenças, reposições ou finalizações existentes.
    try:
        cursor.execute("""
            WITH salvas AS (
                SELECT DISTINCT turma_id, CAST(data AS DATE) AS data FROM presencas
                WHERE CAST(data AS DATE) BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)
                AND status IN ('Presente','Falta','Ausência justificada','Reposição','Antecipação','Não compareceu')
            ), esperados AS (
                SELECT s.turma_id, s.data, a.id AS aluno_id
                FROM salvas s JOIN alunos a ON a.turma_id=s.turma_id
                WHERE NOT EXISTS (
                    SELECT 1 FROM trancamentos_matricula tm
                    WHERE tm.aluno_id=a.id AND tm.turma_id=s.turma_id
                    AND tm.status IN ('Ativo','Encerrado','Destrancado')
                    AND s.data BETWEEN CAST(tm.data_inicio AS DATE) AND COALESCE(CAST(tm.data_destrancamento AS DATE),CAST(tm.data_fim_prevista AS DATE),DATE '9999-12-31')
                ) AND NOT EXISTS (
                    SELECT 1 FROM antecipacoes_aulas aa WHERE aa.aluno_id=a.id
                    AND aa.turma_original_id=s.turma_id AND CAST(aa.data_original AS DATE)=s.data
                    AND aa.status IN ('Agendada','Realizada')
                ) AND NOT EXISTS (
                    SELECT 1 FROM ausencias_futuras af WHERE af.aluno_id=a.id
                    AND af.turma_id=s.turma_id AND CAST(af.data AS DATE)=s.data
                )
                UNION
                SELECT s.turma_id,s.data,r.aluno_id FROM salvas s JOIN reposicoes r
                ON r.turma_reposicao_id=s.turma_id AND CAST(r.data_reposicao AS DATE)=s.data
                WHERE r.status IN ('Agendada','Realizada')
                UNION
                SELECT s.turma_id,s.data,aa.aluno_id FROM salvas s JOIN antecipacoes_aulas aa
                ON aa.turma_antecipada_id=s.turma_id AND CAST(aa.data_antecipada AS DATE)=s.data
                WHERE aa.status IN ('Agendada','Realizada')
            )
            SELECT s.turma_id,s.data FROM salvas s
            WHERE NOT EXISTS (
                SELECT 1 FROM esperados e WHERE e.turma_id=s.turma_id AND e.data=s.data
                AND NOT EXISTS (SELECT 1 FROM presencas p WHERE p.turma_id=e.turma_id
                    AND CAST(p.data AS DATE)=e.data AND p.aluno_id=e.aluno_id
                    AND p.status IN ('Presente','Falta','Ausência justificada','Reposição','Antecipação','Não compareceu'))
            )
        """, (str(inicio), str(fim)))
        antigas = cursor.fetchall()
    except pg8000.dbapi.Error:
        st.warning("Não foi possível conferir chamadas antigas. As finalizações explícitas continuam disponíveis. Consulte os logs do aplicativo.")
        return resultado
    for turma_id, dia in antigas:
        # Uma reabertura explícita sempre prevalece sobre a inferência.
        resultado.setdefault((turma_id, str(dia)[:10]), (True, None, None))
    return resultado

def registrar_finalizacao(turma, dia, concluida):
    cursor.execute("""INSERT INTO chamadas_finalizacao (turma_id,data,finalizada,usuario_nome,finalizada_em)
        VALUES (?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT (turma_id,data) DO UPDATE SET
        finalizada=EXCLUDED.finalizada, usuario_nome=EXCLUDED.usuario_nome,
        finalizada_em=EXCLUDED.finalizada_em""", (turma,str(dia),concluida,usuario[2]))

def confirmar_chamada_historica(turma_id, dia, origem):
    if perfil not in ('admin', 'auxiliar') or dia >= datetime.now(ZoneInfo('America/Bahia')).date():
        return
    cursor.execute("""SELECT p.aluno_id, COALESCE(a.nome, CAST(p.aluno_id AS TEXT)), p.status
        FROM presencas p LEFT JOIN alunos a ON a.id=p.aluno_id
        WHERE p.turma_id=? AND CAST(p.data AS DATE)=CAST(? AS DATE)
        ORDER BY 2, 3""", (turma_id, str(dia)))
    registros = cursor.fetchall()
    if not registros:
        st.caption("Nenhum registro encontrado nesta turma/data. Confira o boletim físico.")
        return
    validos = {'Presente','Falta','Ausência justificada','Reposição','Antecipação','Não compareceu'}
    if any(r[2] not in validos for r in registros):
        st.warning("Há situações não reconhecidas. Confira a chamada antes de confirmar.")
        return
    with st.expander("Conferir registros já salvos"):
        for _, nome, situacao in registros:
            st.write(f"{nome} — {situacao}")
        chave = f"recuperar_{origem}_{turma_id}_{dia}"
        ok = st.checkbox("Conferi o boletim e confirmo que a chamada foi concluída", key=chave+"_ok")
        if st.button("Confirmar chamada já realizada", key=chave, disabled=not ok):
            registrar_finalizacao(turma_id, dia, True)
            st.rerun()


def lembrar_boletim_chamada(data_aula, turmas_presenca, turmas_finalizadas):
    hoje_b = preparar_boletins()
    if data_aula > hoje_b:
        return
    turmas_jm = [t for t in turmas_presenca if instrutor_jose_mario(t[3]) and (sum(int(v or 0) for v in t[4:7]) > 0 or int(t[7] or 0) > 0)]
    ids_finalizadas = {t[0] for t in turmas_finalizadas}
    if not turmas_jm or not all(t[0] in ids_finalizadas for t in turmas_jm):
        return
    cursor.execute("SELECT chamadas, folhas, fotos, arquivo FROM conferencias_boletim_jm WHERE data_boletim = ?", (data_aula,))
    registro = cursor.fetchone()
    if registro is not None and not all(registro):
        st.info("📋 Chamadas do José Mário finalizadas. Confira, fotografe, grampeie e arquive o boletim físico. Marque a conferência na tela Início.")


def preparar_anotacoes_recepcao():
    if perfil == "instrutor":
        return
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS anotacoes_recepcao (
            id SERIAL PRIMARY KEY,
            titulo TEXT NOT NULL,
            mensagem TEXT NOT NULL,
            data_aviso DATE NOT NULL,
            urgente BOOLEAN NOT NULL DEFAULT FALSE,
            concluida BOOLEAN NOT NULL DEFAULT FALSE,
            criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            concluida_em TIMESTAMPTZ
        )
    """)

    cursor.execute("ALTER TABLE anotacoes_recepcao ADD COLUMN IF NOT EXISTS autor_id INTEGER")
    cursor.execute("ALTER TABLE anotacoes_recepcao ADD COLUMN IF NOT EXISTS autor_nome TEXT")


if perfil != 'instrutor':
    preparar_anotacoes_recepcao()

if menu == '⚙️ Gerenciar usuários' and perfil == 'admin':
    st.title('Gerenciar usuários')
    st.caption('Crie contas individuais. Não compartilhe senhas. Alterações de acesso encerram as sessões anteriores no próximo acesso.')
    cursor.execute('SELECT nome FROM instrutores ORDER BY nome')
    nomes_instrutores = [r[0] for r in cursor.fetchall()]
    with st.expander('Nova conta', expanded=True):
        with st.form('gestao_nova_conta'):
            nome_novo = st.text_input('Nome')
            login_novo = st.text_input('Usuário')
            senha_nova = st.text_input('Senha inicial (mínimo 12 caracteres)', type='password')
            perfil_novo = st.selectbox('Perfil', ['admin','auxiliar','instrutor'])
            vinculo_novo = st.selectbox('Instrutor vinculado (somente para perfil instrutor)', [None]+nomes_instrutores)
            criar = st.form_submit_button('Criar usuário')
        if criar:
            login_novo = login_novo.strip().lower()
            if not nome_novo.strip() or not re.fullmatch(r'[a-z0-9_.-]{3,60}', login_novo) or len(senha_nova)<12 or (perfil_novo=='instrutor' and not vinculo_novo):
                st.error('Confira nome, usuário, senha e vínculo do instrutor.')
            else:
                cursor.execute('INSERT INTO gestao_usuarios (login,nome,senha_hash,perfil,instrutor_nome) VALUES (?,?,?,?,?) ON CONFLICT (login) DO NOTHING RETURNING id', (login_novo,nome_novo.strip(),hash_senha(senha_nova),perfil_novo,vinculo_novo if perfil_novo=='instrutor' else None))
                if cursor.fetchone(): st.success('Conta criada.')
                else: st.warning('Usuário já existe.')
    cursor.execute('SELECT id,login,nome,perfil,ativo,instrutor_nome FROM gestao_usuarios ORDER BY nome')
    for uid, login, nome, papel, ativo, vinculo in cursor.fetchall():
        with st.expander(f'{nome} · {login} · {papel}'):
            with st.form(f'gestao_editar_{uid}'):
                nome_edit = st.text_input('Nome', value=nome)
                papel_edit = st.selectbox('Perfil', ['admin','auxiliar','instrutor'], index=['admin','auxiliar','instrutor'].index(papel), disabled=uid==usuario[0])
                ativo_edit = st.checkbox('Acesso ativo', value=ativo, disabled=uid==usuario[0])
                vinculos = [None]+nomes_instrutores
                vinculo_edit = st.selectbox('Instrutor vinculado', vinculos, index=vinculos.index(vinculo) if vinculo in vinculos else 0)
                senha_edit = st.text_input('Nova senha (deixe vazia para manter)', type='password')
                salvar = st.form_submit_button('Salvar alterações')
            if salvar:
                if not nome_edit.strip() or (senha_edit and len(senha_edit)<12) or (papel_edit=='instrutor' and not vinculo_edit):
                    st.error('Confira os campos.')
                else:
                    if uid==usuario[0]: papel_edit, ativo_edit = 'admin', True
                    cursor.execute('UPDATE gestao_usuarios SET nome=?, perfil=?, ativo=?, instrutor_nome=?, versao=versao+1 WHERE id=?', (nome_edit.strip(),papel_edit,ativo_edit,vinculo_edit if papel_edit=='instrutor' else None,uid))
                    if senha_edit:
                        cursor.execute('UPDATE gestao_usuarios SET senha_hash=? WHERE id=?', (hash_senha(senha_edit),uid))
                    if uid==usuario[0]: st.session_state.gestao_versao=usuario[5]+1
                    st.rerun()
elif perfil == 'instrutor' and menu == '🏠 Início':
    st.title('Início')
    st.write(f'Bem-vindo, {usuario[2]}.')
    st.caption('Consulte as turmas, presenças, reposições e seu boletim. Use Anotações para falar com a recepção.')
elif perfil == 'instrutor' and menu == '📅 Turmas':
    st.title('Turmas — consulta')
    cursor.execute('SELECT id,dias,horario,instrutor,limite_alunos FROM turmas ORDER BY dias,horario')
    for tid,dias,hora,inst,limite in cursor.fetchall():
        with st.expander(f'{dias} · {hora} · {inst}'):
            cursor.execute('SELECT nome FROM alunos WHERE turma_id=? ORDER BY nome',(tid,))
            nomes=cursor.fetchall()
            st.caption(f'{len(nomes)}/{limite} alunos')
            for (nome,) in nomes: st.text(nome)
elif perfil == 'instrutor' and menu == '📋 Boletim do instrutor':
    st.title('Meu boletim — consulta')
    st.caption('Valores provisórios, sujeitos à conferência da recepção.')
    hoje_i=datetime.now(ZoneInfo('America/Bahia')).date()
    di=st.date_input('Início',hoje_i.replace(day=1)); df=st.date_input('Fim',hoje_i)
    if not usuario[6]: st.warning('Peça à administração para vincular seu cadastro de instrutor.')
    elif di<=df:
        cursor.execute("SELECT p.data,a.nome,p.status,t.horario FROM presencas p JOIN alunos a ON a.id=p.aluno_id JOIN turmas t ON t.id=p.turma_id WHERE p.instrutor_aula=? AND p.data BETWEEN ? AND ? ORDER BY p.data,t.horario,a.nome",(usuario[6],str(di),str(df)))
        linhas=cursor.fetchall()
        pagas=sum(r[2] in ('Presente','Falta','Reposição','Antecipação') for r in linhas)
        st.metric('Aulas remuneradas',pagas)
        if instrutor_jose_mario(usuario[6]): st.metric('Total estimado',f'R$ {pagas*938/100:.2f}')
        st.table([{'Data':str(r[0]),'Aluno':r[1],'Status':r[2],'Horário':r[3]} for r in linhas])
elif perfil == 'instrutor' and menu == '✅ Presenças':
    st.title('Presenças — consulta')
    secao = st.radio('Consultar',['Histórico de presenças','Reposições','Mapa de vagas'],horizontal=True)
    if secao == 'Histórico de presenças':
        hoje_i=datetime.now(ZoneInfo('America/Bahia')).date()
        di=st.date_input('Início',hoje_i.replace(day=1)); df=st.date_input('Fim',hoje_i)
        if di<=df:
            cursor.execute('SELECT p.data,a.nome,t.dias,t.horario,p.status,p.instrutor_aula FROM presencas p JOIN alunos a ON a.id=p.aluno_id JOIN turmas t ON t.id=p.turma_id WHERE p.data BETWEEN ? AND ? ORDER BY p.data DESC,t.horario,a.nome',(str(di),str(df)))
            st.table([dict(zip(['Data','Aluno','Turma','Horário','Status','Instrutor'],r)) for r in cursor.fetchall()])
    elif secao == 'Reposições':
        filtro=st.selectbox('Situação',['Todas','Pendente','Agendada','Realizada'])
        cursor.execute('SELECT a.nome,r.data_falta,r.data_reposicao,r.status,t.horario FROM reposicoes r JOIN alunos a ON a.id=r.aluno_id LEFT JOIN turmas t ON t.id=r.turma_reposicao_id ORDER BY r.data_falta DESC')
        st.table([dict(zip(['Aluno','Falta','Reposição','Status','Horário'],r)) for r in cursor.fetchall() if filtro=='Todas' or r[3]==filtro])
    else:
        st.subheader("🔎 Mapa de vagas para reposição")

        st.caption(
            "Consulte rapidamente os horários com encaixe disponível. "
            "O cálculo considera vagas fixas, ausências futuras já registradas, "
            "trancamentos e reposições já agendadas."
        )

        col_filtro_1, col_filtro_2 = st.columns([1, 2])

        with col_filtro_1:
            horizonte_vagas = st.selectbox(
                "Mostrar próximos",
                [7, 14, 30],
                index=1,
                format_func=lambda x: f"{x} dias",
                key="horizonte_mapa_vagas"
            )

        inicio_mapa_vagas = datetime.now(ZoneInfo("America/Bahia")).date()

        fim_mapa_vagas = (
            inicio_mapa_vagas
            + timedelta(days=horizonte_vagas - 1)
        )

        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                COALESCE(t.limite_alunos, 4),
                COUNT(a.id) AS total_fixos
            FROM turmas t
            LEFT JOIN alunos a
                ON a.turma_id = t.id
            GROUP BY
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos
            ORDER BY t.horario
        """)

        turmas_mapa_vagas = cursor.fetchall()

        cursor.execute("""
            SELECT
                turma_id,
                data,
                COUNT(*)
            FROM ausencias_futuras
            WHERE data BETWEEN ? AND ?
            GROUP BY turma_id, data
        """, (
            str(inicio_mapa_vagas),
            str(fim_mapa_vagas)
        ))

        ausencias_por_turma_data = {
            (r[0], str(r[1])[:10]): (r[2] or 0)
            for r in cursor.fetchall()
        }

        # Trancamentos também liberam a vaga temporariamente.
        cursor.execute("""
            SELECT
                aluno_id,
                turma_id,
                data_inicio,
                data_fim_prevista
            FROM trancamentos_matricula
            WHERE status = 'Ativo'
            AND data_inicio <= ?
            AND (
                data_fim_prevista IS NULL
                OR data_fim_prevista >= ?
            )
        """, (
            str(fim_mapa_vagas),
            str(inicio_mapa_vagas)
        ))

        trancamentos_mapa_vagas = cursor.fetchall()

        cursor.execute("""
            SELECT
                turma_reposicao_id,
                data_reposicao,
                COUNT(*)
            FROM reposicoes
            WHERE status = 'Agendada'
            AND data_reposicao BETWEEN ? AND ?
            AND turma_reposicao_id IS NOT NULL
            GROUP BY turma_reposicao_id, data_reposicao
        """, (
            str(inicio_mapa_vagas),
            str(fim_mapa_vagas)
        ))

        reposicoes_por_turma_data = {
            (r[0], str(r[1])[:10]): (r[2] or 0)
            for r in cursor.fetchall()
        }

        # Antecipações já agendadas também ocupam vaga.
        cursor.execute("""
            SELECT
                turma_antecipada_id,
                data_antecipada,
                COUNT(*)
            FROM antecipacoes_aulas
            WHERE status = 'Agendada'
            AND data_antecipada BETWEEN ? AND ?
            GROUP BY turma_antecipada_id, data_antecipada
        """, (
            str(inicio_mapa_vagas),
            str(fim_mapa_vagas)
        ))

        antecipacoes_por_turma_data = {
            (r[0], str(r[1])[:10]): (r[2] or 0)
            for r in cursor.fetchall()
        }

        dias_sem_aula_mapa = {
            dia.isoformat() for dia in calendario_sem_aula()
            if inicio_mapa_vagas <= dia <= fim_mapa_vagas
        }

        disponibilidade_por_data = {}
        total_encaixes_disponiveis = 0

        data_mapa = inicio_mapa_vagas

        while data_mapa <= fim_mapa_vagas:
            chave_data = str(data_mapa)

            if chave_data not in dias_sem_aula_mapa:
                vagas_do_dia = []

                for turma_mapa in turmas_mapa_vagas:
                    if (
                        data_mapa.weekday()
                        not in obter_dias_semana(
                            turma_mapa[1]
                        )
                    ):
                        continue

                    turma_id_mapa = turma_mapa[0]
                    limite_mapa = int(
                        turma_mapa[4] or 4
                    )
                    fixos_mapa = int(
                        turma_mapa[5] or 0
                    )

                    liberadas_mapa = int(
                        ausencias_por_turma_data.get(
                            (
                                turma_id_mapa,
                                chave_data
                            ),
                            0
                        )
                    )

                    alunos_trancados_data = set()

                    for trancamento_mapa in (
                        trancamentos_mapa_vagas
                    ):
                        if (
                            trancamento_mapa[1]
                            != turma_id_mapa
                        ):
                            continue

                        inicio_trancamento_mapa = (
                            trancamento_mapa[2]
                        )

                        fim_trancamento_mapa = (
                            trancamento_mapa[3]
                        )

                        if (
                            data_mapa
                            >= inicio_trancamento_mapa
                            and (
                                fim_trancamento_mapa
                                is None
                                or data_mapa
                                <= fim_trancamento_mapa
                            )
                        ):
                            alunos_trancados_data.add(
                                trancamento_mapa[0]
                            )

                    liberadas_mapa += len(
                        alunos_trancados_data
                    )

                    repos_agendadas_mapa = int(
                        reposicoes_por_turma_data.get(
                            (
                                turma_id_mapa,
                                chave_data
                            ),
                            0
                        )
                    )

                    antecipacoes_agendadas_mapa = int(
                        antecipacoes_por_turma_data.get(
                            (
                                turma_id_mapa,
                                chave_data
                            ),
                            0
                        )
                    )

                    fixos_presentes_estimados = max(
                        fixos_mapa - liberadas_mapa,
                        0
                    )

                    ocupacao_estimada = (
                        fixos_presentes_estimados
                        + repos_agendadas_mapa
                        + antecipacoes_agendadas_mapa
                    )

                    vagas_disponiveis_mapa = max(
                        limite_mapa
                        - ocupacao_estimada,
                        0
                    )

                    if vagas_disponiveis_mapa > 0:
                        vagas_do_dia.append(
                            (
                                turma_mapa,
                                vagas_disponiveis_mapa,
                                liberadas_mapa,
                                repos_agendadas_mapa,
                                antecipacoes_agendadas_mapa
                            )
                        )

                        total_encaixes_disponiveis += (
                            vagas_disponiveis_mapa
                        )

                if vagas_do_dia:
                    disponibilidade_por_data[
                        data_mapa
                    ] = vagas_do_dia

            data_mapa += timedelta(days=1)

        st.metric('Encaixes disponíveis', total_encaixes_disponiveis)
        for dia, vagas in disponibilidade_por_data.items():
            with st.expander(dia.strftime('%d/%m/%Y')):
                for turma, quantidade, *_ in vagas:
                    st.text(f'{turma[2]} · {quantidade} vaga(s) · {turma[3]}')
elif perfil == 'instrutor' and menu != '📝 Anotações':
    st.error('Acesso não autorizado.')
    st.stop()
elif menu == "🏠 Início":
    st.title("Início")
    preparar_anotacoes_recepcao()
    cursor.execute("""
        SELECT COUNT(*) FROM anotacoes_recepcao
        WHERE NOT concluida AND data_aviso <= ?
    """, (datetime.now(ZoneInfo("America/Bahia")).date(),))
    total_avisos_recepcao = int(cursor.fetchone()[0] or 0)
    if total_avisos_recepcao:
        st.button(
            f"📝 Recados da recepção — {total_avisos_recepcao} pendente(s)",
            key="atalho_recados_inicio", use_container_width=True,
            on_click=trocar_menu, args=("📝 Anotações",)
        )
    mostrar_boletins_inicio()

    from datetime import date
    import calendar

    hoje = date.today()
    ano_atual = hoje.year
    mes_atual = hoje.month

    ultimo_dia = calendar.monthrange(
        ano_atual,
        mes_atual
    )[1]

    data_inicio_mes = (
        f"{ano_atual}-"
        f"{mes_atual:02d}-01"
    )

    data_fim_mes = (
        f"{ano_atual}-"
        f"{mes_atual:02d}-"
        f"{ultimo_dia:02d}"
    )

    meses = [
        "Janeiro",
        "Fevereiro",
        "Março",
        "Abril",
        "Maio",
        "Junho",
        "Julho",
        "Agosto",
        "Setembro",
        "Outubro",
        "Novembro",
        "Dezembro"
    ]

    st.caption(
        f"Resumo de {meses[mes_atual - 1]} de {ano_atual}"
    )

    # =========================
    # ALERTA DE TRANCAMENTOS
    # =========================
    cursor.execute("""
        SELECT
            a.nome,
            tm.data_inicio,
            tm.data_fim_prevista,
            tm.garantia_ate,
            tm.vaga_mantida_ate
        FROM trancamentos_matricula tm
        INNER JOIN alunos a
            ON a.id = tm.aluno_id
        WHERE tm.status = 'Ativo'
        AND tm.data_inicio <= CURRENT_DATE
        AND (
            tm.data_fim_prevista IS NULL
            OR tm.data_fim_prevista >= CURRENT_DATE
        )
        ORDER BY a.nome
    """)

    trancamentos_inicio = cursor.fetchall()

    trancamentos_precisam_pagamento = []

    for trancamento_inicio in trancamentos_inicio:
        garantia_inicio = trancamento_inicio[3]
        mantida_ate_inicio = trancamento_inicio[4]

        protegida_ate_inicio = (
            mantida_ate_inicio
            if (
                mantida_ate_inicio
                and mantida_ate_inicio > garantia_inicio
            )
            else garantia_inicio
        )

        if protegida_ate_inicio < hoje:
            trancamentos_precisam_pagamento.append(
                (
                    trancamento_inicio[0],
                    protegida_ate_inicio
                )
            )

    if trancamentos_precisam_pagamento:
        st.warning(
            f"🔒 {len(trancamentos_precisam_pagamento)} "
            f"matrícula(s) trancada(s) ultrapassaram o período "
            f"de garantia da vaga. É necessário confirmar a "
            f"mensalidade para continuar mantendo a vaga."
        )

        with st.expander(
            "Ver alunos que precisam manter a vaga",
            expanded=False
        ):
            for nome_trancado, data_limite in (
                trancamentos_precisam_pagamento
            ):
                st.write(
                    f"**{nome_trancado}** — garantia encerrada em "
                    f"{data_limite.strftime('%d/%m/%Y')}"
                )

    # =========================
    # ALERTA DE CHAMADAS PENDENTES
    # NO TOPO DA PÁGINA INÍCIO
    # Conta somente a partir de 10/11/2026
    # =========================
    data_inicio_alerta_chamadas = hoje - timedelta(days=30)

    chamadas_pendentes_anteriores = []

    ontem_alerta = hoje - timedelta(days=1)

    # Dias em que não houve aula
    dias_sem_aula_alerta = calendario_sem_aula()

    if ontem_alerta >= data_inicio_alerta_chamadas:

        # Turmas atuais e quantidade de alunos fixos
        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                COUNT(a.id) AS total_fixos
            FROM turmas t
            LEFT JOIN alunos a
                ON a.turma_id = t.id
            GROUP BY
                t.id,
                t.dias,
                t.horario
            ORDER BY
                t.horario,
                t.dias
        """)

        turmas_alerta_chamada = cursor.fetchall()

        cursor.execute("""
            SELECT
                aluno_id,
                turma_id,
                data_inicio,
                data_fim_prevista
            FROM trancamentos_matricula
            WHERE data_inicio <= ?
            AND (
                data_fim_prevista IS NULL
                OR data_fim_prevista >= ?
            )
            AND status IN ('Ativo', 'Encerrado', 'Destrancado')
        """, (
            str(ontem_alerta),
            str(data_inicio_alerta_chamadas)
        ))

        trancamentos_alerta = cursor.fetchall()

        # Quantidade de presenças registradas por turma/data
        cursor.execute("""
            SELECT
                turma_id,
                data,
                COUNT(DISTINCT aluno_id) AS total_registrado
            FROM presencas
            WHERE data BETWEEN ? AND ?
            GROUP BY turma_id, data
        """, (
            str(data_inicio_alerta_chamadas),
            str(ontem_alerta)
        ))

        registros_brutos_alerta = cursor.fetchall()
        conclusoes_alerta = finalizacoes_periodo(data_inicio_alerta_chamadas, ontem_alerta)
        registros_presencas_alerta = {}

        for registro in registros_brutos_alerta:
            chave = (
                registro[0],
                str(registro[1])[:10]
            )
            registros_presencas_alerta[chave] = (
                registro[2] or 0
            )

        # Reposições agendadas por turma/data
        cursor.execute("""
            SELECT
                turma_reposicao_id,
                data_reposicao,
                COUNT(*) AS total_reposicoes
            FROM reposicoes
            WHERE
                status = 'Agendada'
                AND data_reposicao BETWEEN ? AND ?
                AND turma_reposicao_id IS NOT NULL
            GROUP BY
                turma_reposicao_id,
                data_reposicao
        """, (
            str(data_inicio_alerta_chamadas),
            str(ontem_alerta)
        ))

        reposicoes_alerta = {}

        for registro in cursor.fetchall():
            chave = (
                registro[0],
                str(registro[1])[:10]
            )
            reposicoes_alerta[chave] = (
                registro[2] or 0
            )

        data_verificacao = (
            data_inicio_alerta_chamadas
        )

        while data_verificacao <= ontem_alerta:

            if (
                data_verificacao
                not in dias_sem_aula_alerta
            ):
                for turma_alerta in (
                    turmas_alerta_chamada
                ):
                    turma_id_alerta = (
                        turma_alerta[0]
                    )

                    dias_turma_alerta = (
                        turma_alerta[1]
                    )

                    horario_turma_alerta = (
                        turma_alerta[2]
                    )

                    total_fixos_alerta = (
                        turma_alerta[3]
                        or 0
                    )

                    dias_semana_turma = (
                        obter_dias_semana(
                            dias_turma_alerta
                        )
                    )

                    if (
                        data_verificacao.weekday()
                        not in dias_semana_turma
                    ):
                        continue

                    chave_chamada = (
                        turma_id_alerta,
                        str(data_verificacao)
                    )

                    total_reposicoes_alerta = (
                        reposicoes_alerta.get(
                            chave_chamada,
                            0
                        )
                    )

                    trancados_na_data_alerta = set()

                    for trancamento_alerta in trancamentos_alerta:
                        if trancamento_alerta[1] != turma_id_alerta:
                            continue

                        inicio_tm_alerta = trancamento_alerta[2]
                        fim_tm_alerta = trancamento_alerta[3]

                        if (
                            data_verificacao >= inicio_tm_alerta
                            and (
                                fim_tm_alerta is None
                                or data_verificacao <= fim_tm_alerta
                            )
                        ):
                            trancados_na_data_alerta.add(
                                trancamento_alerta[0]
                            )

                    total_esperado_alerta = (
                        max(
                            total_fixos_alerta
                            - len(trancados_na_data_alerta),
                            0
                        )
                        + total_reposicoes_alerta
                    )

                    # Turma sem ninguém previsto não gera alerta.
                    if total_esperado_alerta <= 0 and not registros_presencas_alerta.get(chave_chamada, 0):
                        continue

                    total_registrado_alerta = (
                        registros_presencas_alerta.get(
                            chave_chamada,
                            0
                        )
                    )

                    # Só considera finalizada quando todos
                    # os alunos esperados foram registrados.
                    if not conclusoes_alerta.get(chave_chamada, (False,))[0]:
                        faltam_registrar = (
                            max(0, total_esperado_alerta - total_registrado_alerta)
                        )

                        chamadas_pendentes_anteriores.append(
                            (
                                data_verificacao,
                                dias_turma_alerta,
                                horario_turma_alerta,
                                total_registrado_alerta,
                                total_esperado_alerta,
                                faltam_registrar,
                                turma_id_alerta
                            )
                        )

            data_verificacao += timedelta(
                days=1
            )

    if len(chamadas_pendentes_anteriores) > 0:

        st.warning(
            f"⚠️ Existem "
            f"{len(chamadas_pendentes_anteriores)} "
            f"chamada(s) de dias anteriores "
            f"sem confirmação de conclusão. Confira os registros existentes antes de refazer."
        )

        with st.expander(
            "🔎 Ver chamadas pendentes",
            expanded=False
        ):
            chamadas_pendentes_anteriores.sort(
                key=lambda item: (
                    item[0],
                    str(item[2] or "")
                ),
                reverse=True
            )

            for chamada_pendente in (
                chamadas_pendentes_anteriores
            ):
                data_pendente = chamada_pendente[0]
                dias_pendente = chamada_pendente[1]
                horario_pendente = chamada_pendente[2]
                registrados_pendente = chamada_pendente[3]
                esperados_pendente = chamada_pendente[4]

                st.write(
                    f"📅 "
                    f"{data_pendente.strftime('%d/%m/%Y')} "
                    f"| 🕐 {horario_pendente} "
                    f"| {dias_pendente} "
                    f"| {registrados_pendente}/"
                    f"{esperados_pendente} registrados (referência atual)"
                )
                confirmar_chamada_historica(chamada_pendente[6], data_pendente, "inicio")

        st.divider()

    # =========================
    # ALUNOS, TURMAS E VAGAS
    # =========================
    cursor.execute("""
        SELECT COUNT(*)
        FROM alunos
    """)

    total_alunos = cursor.fetchone()[0] or 0

    cursor.execute("""
        SELECT SUM(limite_alunos)
        FROM turmas
    """)

    total_vagas = cursor.fetchone()[0] or 0

    vagas_disponiveis = (
        total_vagas - total_alunos
    )

    if vagas_disponiveis < 0:
        vagas_disponiveis = 0

    cursor.execute("""
        SELECT COUNT(*)
        FROM turmas
    """)

    total_turmas = cursor.fetchone()[0] or 0

    # =========================
    # DADOS PARA RENOVAÇÕES
    # =========================
    cursor.execute("""
        SELECT
            a.id,
            a.nome,
            t.dias,
            f.data_inicio_ciclo,
            f.plano
        FROM alunos a
        INNER JOIN turmas t
            ON t.id = a.turma_id
        LEFT JOIN LATERAL (
            SELECT
                data_inicio_ciclo,
                plano
            FROM financeiro
            WHERE aluno_id = a.id
            AND data_inicio_ciclo IS NOT NULL
            ORDER BY
                data_inicio_ciclo DESC,
                id DESC
            LIMIT 1
        ) f ON TRUE
        WHERE a.turma_id IS NOT NULL
        ORDER BY a.nome
    """)

    dados_renovacoes = cursor.fetchall()

    # =========================
    # DIAS SEM AULA USADOS NAS RENOVAÇÕES
    # =========================
    dias_sem_aula_inicio = calendario_sem_aula()

    renovacoes_atrasadas = []
    renovacoes_hoje = []
    renovacoes_proximas = []

    for registro in dados_renovacoes:
        aluno_nome = registro[1]
        dias_turma = registro[2]
        data_pagamento_aluno = registro[3]
        plano_aluno = registro[4]

        if not dias_turma:
            continue

        if not data_pagamento_aluno:
            continue

        if isinstance(
            data_pagamento_aluno,
            (date, datetime)
        ):
            data_inicio_ciclo = (
                data_pagamento_aluno.date()
                if isinstance(
                    data_pagamento_aluno,
                    datetime
                )
                else data_pagamento_aluno
            )
        else:
            data_inicio_ciclo = datetime.strptime(
                str(data_pagamento_aluno)[:10],
                "%Y-%m-%d"
            ).date()

        if plano_aluno == "8 aulas":
            quantidade_aulas = 8
        else:
            quantidade_aulas = 24

        data_prevista = calcular_data_renovacao(
            data_inicio_ciclo,
            dias_turma,
            quantidade_aulas,
            dias_sem_aula_inicio,
            antecipacoes_realizadas_no_fechamento(registro[0], dias_sem_aula_inicio)
        )

        if data_prevista:
            diferenca = (data_prevista - hoje).days

            if diferenca < 0:
                renovacoes_atrasadas.append(
                    (
                        aluno_nome,
                        data_prevista,
                        abs(diferenca)
                    )
                )

            elif diferenca == 0:
                renovacoes_hoje.append(
                    (
                        aluno_nome,
                        data_prevista
                    )
                )

            elif diferenca <= 7:
                renovacoes_proximas.append(
                    (
                        aluno_nome,
                        data_prevista,
                        diferenca
                    )
                )
    st.divider()
    st.subheader("🔔 Renovações")

    if "filtro_renovacoes_inicio" not in st.session_state:
        st.session_state["filtro_renovacoes_inicio"] = ""

    col1, col2, col3 = st.columns(3)

    with col1:
        with st.container(border=True):
            st.markdown("##### 🔴 Atrasadas")
            st.markdown(f"### {len(renovacoes_atrasadas)}")
            if st.button(
                "Ver informações",
                key="inicio_btn_renovacoes_atrasadas",
                use_container_width=True
            ):
                st.session_state["filtro_renovacoes_inicio"] = "Atrasada"

    with col2:
        with st.container(border=True):
            st.markdown("##### 📅 Hoje")
            st.markdown(f"### {len(renovacoes_hoje)}")
            if st.button(
                "Ver informações",
                key="inicio_btn_renovacoes_hoje",
                use_container_width=True
            ):
                st.session_state["filtro_renovacoes_inicio"] = "Hoje"

    with col3:
        with st.container(border=True):
            st.markdown("##### ⚠️ Próximos 7 dias")
            st.markdown(f"### {len(renovacoes_proximas)}")
            if st.button(
                "Ver informações",
                key="inicio_btn_renovacoes_proximas",
                use_container_width=True
            ):
                st.session_state["filtro_renovacoes_inicio"] = "Próxima"

    total_alertas = (
        len(renovacoes_atrasadas)
        + len(renovacoes_hoje)
        + len(renovacoes_proximas)
    )

    lista_renovacoes = []

    for (
        nome,
        data_renovacao,
        dias_atraso
    ) in renovacoes_atrasadas:
        lista_renovacoes.append(
            (
                nome,
                data_renovacao,
                "Atrasada",
                dias_atraso
            )
        )

    for nome, data_renovacao in renovacoes_hoje:
        lista_renovacoes.append(
            (
                nome,
                data_renovacao,
                "Hoje",
                0
            )
        )

    for (
        nome,
        data_renovacao,
        dias_restantes
    ) in renovacoes_proximas:
        lista_renovacoes.append(
            (
                nome,
                data_renovacao,
                "Próxima",
                dias_restantes
            )
        )

    lista_renovacoes.sort(
        key=lambda item: (
            abs((item[1] - hoje).days),
            item[1]
        )
    )

    if total_alertas == 0:
        st.caption(
            "✅ Nenhuma renovação prevista para os próximos 7 dias."
        )
    else:
        filtro_ativo = st.session_state.get(
            "filtro_renovacoes_inicio",
            ""
        )

        if filtro_ativo:
            with st.container(border=True):
                topo1, topo2 = st.columns([5, 1])

                with topo1:
                    st.markdown(
                        f"#### 📋 Detalhes: {filtro_ativo}"
                    )

                with topo2:
                    if st.button(
                        "Limpar",
                        key="limpar_filtro_renovacoes_inicio",
                        use_container_width=True
                    ):
                        st.session_state["filtro_renovacoes_inicio"] = ""
                        st.rerun()

                exibidos = 0

                for (
                    nome,
                    data_renovacao,
                    tipo,
                    quantidade_dias
                ) in lista_renovacoes:
                    if tipo != filtro_ativo:
                        continue

                    exibidos += 1

                    if tipo == "Hoje":
                        status_texto = "📅 vence hoje"
                    elif tipo == "Atrasada":
                        status_texto = (
                            f"🔴 {quantidade_dias} dia(s) em atraso"
                        )
                    else:
                        status_texto = (
                            f"⚠️ vence em {quantidade_dias} dia(s)"
                        )

                    st.write(
                        f"**{nome}** — {data_renovacao.strftime('%d/%m/%Y')} | {status_texto}"
                    )

                if exibidos == 0:
                    st.caption(
                        "Nenhum registro para esse quadro."
                    )
        else:
            st.caption(
                "Clique em um dos quadros acima para ver os detalhes."
            )

    # =========================
    # PILATES
    # =========================

    cursor.execute("""
        SELECT
            SUM(valor_liquido)
        FROM financeiro
        WHERE status = 'Pago'
        AND data_pagamento BETWEEN ? AND ?
    """, (
        data_inicio_mes,
        data_fim_mes
    ))

    receita_pilates = (
        cursor.fetchone()[0] or 0
    )

    cursor.execute("""
        SELECT
            SUM(valor)
        FROM financeiro
        WHERE status = 'Pendente'
        AND data_pagamento BETWEEN ? AND ?
    """, (
        data_inicio_mes,
        data_fim_mes
    ))

    pagamentos_pendentes = (
        cursor.fetchone()[0] or 0
    )

    # =========================
    # FISIOTERAPIA
    # =========================

    cursor.execute("""
        SELECT
            COUNT(*),
            SUM(valor_liquido)
        FROM fisioterapia
        WHERE data BETWEEN ? AND ?
    """, (
        data_inicio_mes,
        data_fim_mes
    ))

    resumo_fisio = cursor.fetchone()

    atendimentos_fisio = (
        resumo_fisio[0] or 0
    )

    receita_fisio = (
        resumo_fisio[1] or 0
    )

    # =========================
    # DESPESAS
    # =========================

    cursor.execute("""
        SELECT
            SUM(valor)
        FROM despesas
        WHERE data BETWEEN ? AND ?
    """, (
        data_inicio_mes,
        data_fim_mes
    ))

    despesas_mes = (
        cursor.fetchone()[0] or 0
    )

    # =========================
    # RESULTADO
    # =========================

    receita_total = (
        receita_pilates
        + receita_fisio
    )

    resultado_mes = (
        receita_total
        - despesas_mes
    )

    # =========================
    # PRIMEIRA LINHA
    # =========================

    st.subheader("Visão geral")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "👥 Alunos",
        total_alunos
    )

    col2.metric(
        "📅 Turmas",
        total_turmas
    )

    col3.metric(
        "🪑 Vagas disponíveis",
        vagas_disponiveis
    )

    col4.metric(
        "🩺 Atendimentos Fisio",
        atendimentos_fisio
    )   
    # =========================
    # TURMAS - VISÃO COMPACTA
    # =========================
    cursor.execute("""
        SELECT
            t.id,
            t.dias,
            t.horario,
            t.limite_alunos,
            COUNT(a.id) AS total_alunos
        FROM turmas t
        LEFT JOIN alunos a
            ON a.turma_id = t.id
        GROUP BY
            t.id,
            t.dias,
            t.horario,
            t.limite_alunos
        ORDER BY
            t.dias,
            t.horario
    """)

    ocupacao_turmas = cursor.fetchall()

    turmas_com_vaga = []

    for turma in ocupacao_turmas:
        limite = turma[3] or 0
        ocupadas = turma[4] or 0

        vagas = limite - ocupadas

        if vagas > 0:
            turmas_com_vaga.append(
                (
                    turma[1],
                    turma[2],
                    vagas
                )
            )

    col_turmas_1, col_turmas_2 = st.columns(2)

    # =========================
    # TURMAS COM VAGA
    # =========================
    with col_turmas_1:
        with st.expander(
            f"🪑 Turmas com vaga "
            f"({len(turmas_com_vaga)})",
            expanded=False
        ):
            if len(turmas_com_vaga) == 0:
                st.caption(
                    "Nenhuma turma com vaga."
                )

            else:
                for (
                    dias,
                    horario,
                    vagas
                ) in turmas_com_vaga:
                    st.write(
                        f"🟢 **{horario}** | "
                        f"{dias} | "
                        f"{vagas} vaga(s)"
                    )

    # =========================
    # OCUPAÇÃO DAS TURMAS
    # =========================
    with col_turmas_2:
        with st.expander(
            f"📊 Ocupação das turmas "
            f"({len(ocupacao_turmas)})",
            expanded=False
        ):
            if len(ocupacao_turmas) == 0:
                st.caption(
                    "Nenhuma turma cadastrada."
                )

            else:
                for turma in ocupacao_turmas:
                    dias = turma[1]
                    horario = turma[2]
                    limite = turma[3] or 0
                    total_alunos = turma[4] or 0

                    vagas = (
                        limite
                        - total_alunos
                    )

                    if vagas < 0:
                        vagas = 0

                    if vagas == 0:
                        status = "🔴 Lotada"

                    elif vagas == 1:
                        status = "🟡 Última vaga"

                    else:
                        status = "🟢 Disponível"

                    st.write(
                        f"**{horario}** | "
                        f"{dias} | "
                        f"{total_alunos}/{limite} | "
                        f"{status}"
                    )


elif menu == "📝 Anotações":
    st.title("Anotações da recepção")
    preparar_anotacoes_recepcao()
    hoje_recados = datetime.now(ZoneInfo("America/Bahia")).date()
    st.caption("Deixe recados e tarefas para a equipe da recepção. Os avisos ficam salvos até serem concluídos.")
    cursor.execute("""
        SELECT id, titulo, mensagem, data_aviso, urgente, concluida, concluida_em, autor_id, autor_nome
        FROM anotacoes_recepcao
        ORDER BY urgente DESC, data_aviso, id DESC
    """)
    recados = cursor.fetchall()
    pendentes_rec = [r for r in recados if not r[5] and r[3] <= hoje_recados]
    futuros_rec = [r for r in recados if not r[5] and r[3] > hoje_recados]
    concluidos_rec = [r for r in recados if r[5]]
    a_rec, b_rec, c_rec = st.columns(3)
    a_rec.metric("📌 Pendentes", len(pendentes_rec))
    b_rec.metric("📅 Programados", len(futuros_rec))
    c_rec.metric("✅ Concluídos", len(concluidos_rec))
    with st.expander("➕ Nova anotação", expanded=not bool(recados)):
        with st.form("nova_anotacao_recepcao", clear_on_submit=True):
            titulo_rec = st.text_input("Assunto", max_chars=150)
            mensagem_rec = st.text_area("Recado ou tarefa", max_chars=4000)
            col_data_rec, col_urg_rec = st.columns(2)
            data_rec = col_data_rec.date_input("Data do aviso", value=hoje_recados, min_value=hoje_recados)
            urgente_rec = col_urg_rec.checkbox("Importante")
            salvar_rec = st.form_submit_button("Salvar anotação", use_container_width=True)
        if salvar_rec:
            if not titulo_rec.strip() or not mensagem_rec.strip():
                st.warning("Preencha o assunto e o recado.")
            else:
                cursor.execute("""
                    INSERT INTO anotacoes_recepcao (titulo, mensagem, data_aviso, urgente, autor_id, autor_nome)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (titulo_rec.strip(), mensagem_rec.strip(), data_rec, urgente_rec, usuario[0], usuario[2]))
                st.rerun()
    filtro_rec = st.radio("Mostrar", ["Pendentes", "Programados", "Concluídos"], horizontal=True, key="filtro_recados_recepcao")
    lista_rec = {"Pendentes": pendentes_rec, "Programados": futuros_rec, "Concluídos": concluidos_rec}[filtro_rec]
    if not lista_rec:
        st.caption("Nenhuma anotação nesta categoria.")
    for rec in lista_rec:
        rid, titulo, mensagem, dia, urgente, concluida, quando, autor_id, autor_nome = rec
        with st.container(border=True):
            st.text(("🔴 " if urgente else "📝 ") + titulo)
            st.caption(f"Aviso: {dia.strftime('%d/%m/%Y')}" + (" • Importante" if urgente else ""))
            st.caption("Autor: " + (autor_nome or "Registro anterior"))
            st.text(mensagem)
            if perfil == "instrutor" and autor_id != usuario[0]:
                continue
            if concluida and quando:
                st.caption("Concluído em " + quando.astimezone(ZoneInfo("America/Bahia")).strftime("%d/%m/%Y às %H:%M"))
            if st.button("Reabrir anotação" if concluida else "✅ Marcar como concluída", key=f"concluir_recado_{rid}", use_container_width=True):
                cursor.execute("""
                    UPDATE anotacoes_recepcao SET concluida = ?,
                    concluida_em = CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END
                    WHERE id = ?
                """, (not concluida, not concluida, rid))
                st.rerun()
            with st.expander("Editar anotação"):
                with st.form(f"editar_recado_{rid}"):
                    novo_titulo = st.text_input("Assunto", value=titulo, max_chars=150)
                    nova_mensagem = st.text_area("Recado", value=mensagem, max_chars=4000)
                    nova_data = st.date_input("Data do aviso", value=dia)
                    nova_urgencia = st.checkbox("Importante", value=urgente)
                    salvar_edicao = st.form_submit_button("Salvar alterações")
                if salvar_edicao:
                    if not novo_titulo.strip() or not nova_mensagem.strip():
                        st.warning("Preencha o assunto e o recado.")
                    else:
                        cursor.execute("""
                            UPDATE anotacoes_recepcao SET titulo=?, mensagem=?, data_aviso=?, urgente=? WHERE id=?
                        """, (novo_titulo.strip(), nova_mensagem.strip(), nova_data, nova_urgencia, rid))
                        st.rerun()

elif menu == "👥 Alunos":
    st.title("Alunos")

    # =========================
    # QUADROS-RESUMO DE ALUNOS
    # =========================
    cursor.execute("""
        SELECT COUNT(*)
        FROM alunos
    """)
    total_alunos_quadro = cursor.fetchone()[0] or 0

    cursor.execute("""
        SELECT COUNT(*)
        FROM turmas
    """)
    total_turmas_quadro = cursor.fetchone()[0] or 0

    cursor.execute("""
        SELECT COALESCE(SUM(limite_alunos), 0)
        FROM turmas
    """)
    capacidade_total_quadro = cursor.fetchone()[0] or 0

    vagas_quadro = max(
        capacidade_total_quadro - total_alunos_quadro,
        0
    )

    cursor.execute("""
        SELECT COUNT(*)
        FROM trancamentos_matricula
        WHERE status = 'Ativo'
        AND data_inicio <= CURRENT_DATE
        AND (
            data_fim_prevista IS NULL
            OR data_fim_prevista >= CURRENT_DATE
        )
    """)

    total_trancados_quadro = cursor.fetchone()[0] or 0

    col_alunos_1, col_alunos_2, col_alunos_3, col_alunos_4 = (
        st.columns(4)
    )

    col_alunos_1.metric(
        "👥 Alunos cadastrados",
        total_alunos_quadro
    )

    col_alunos_2.metric(
        "🗓️ Turmas",
        total_turmas_quadro
    )

    col_alunos_3.metric(
        "🪑 Vagas fixas disponíveis",
        vagas_quadro
    )

    col_alunos_4.metric(
        "🔒 Matrículas trancadas",
        total_trancados_quadro
    )

    st.divider()
    historico_direto_id = st.session_state.get(
        "historico_aluno_direto_id"
    )

    aba_padrao_alunos = (
        "📚 Histórico do aluno"
        if historico_direto_id
        else "➕ Cadastrar"
    )

    (
        aba_cadastro,
        aba_lista,
        aba_edicao,
        aba_trancamento,
        aba_historico_aluno
    ) = st.tabs(
        [
            "➕ Cadastrar",
            "👥 Alunos cadastrados",
            "✏️ Editar / Excluir",
            "🔒 Trancar / Destrancar",
            "📚 Histórico do aluno"
        ],
        default=aba_padrao_alunos
    )

    # =========================
    # ABA 1 - CADASTRAR
    # =========================
    with aba_cadastro:
        st.subheader("Cadastrar aluno")

        cursor.execute("""
            SELECT
                turmas.id,
                turmas.dias,
                turmas.horario,
                turmas.limite_alunos,
                COUNT(alunos.id) AS ocupados
            FROM turmas
            LEFT JOIN alunos
                ON alunos.turma_id = turmas.id
            GROUP BY
                turmas.id,
                turmas.dias,
                turmas.horario,
                turmas.limite_alunos
            HAVING COUNT(alunos.id) < turmas.limite_alunos
            ORDER BY
                turmas.dias,
                turmas.horario
        """)

        turmas_cadastradas = cursor.fetchall()

        if len(turmas_cadastradas) == 0:
            st.warning(
                "Não há turmas com vagas disponíveis."
            )

        else:
            opcoes_turmas = {
                f"{t[1]} - {t[2]} | {t[3] - t[4]} vaga(s)": t[0]
                for t in turmas_cadastradas
            }

            st.markdown(
                """
                <style>
                /* Cadastro de aluno mais compacto */
                div[data-testid="stForm"] label p {
                    font-size: 0.82rem !important;
                    font-weight: 600 !important;
                }

                div[data-testid="stForm"] input {
                    min-height: 40px !important;
                    font-size: 0.90rem !important;
                }

                div[data-testid="stForm"] [data-baseweb="select"] > div {
                    min-height: 40px !important;
                    font-size: 0.90rem !important;
                }

                div[data-testid="stForm"] [data-testid="stVerticalBlock"] {
                    gap: 0.55rem !important;
                }
                </style>
                """,
                unsafe_allow_html=True
            )

            with st.form(
                "form_cadastro_aluno",
                clear_on_submit=True
            ):
                st.caption(
                    "Preencha os dados abaixo. Os campos foram "
                    "organizados lado a lado para facilitar a visualização."
                )

                col_cad_1, col_cad_2 = st.columns(2)

                with col_cad_1:
                    nome = st.text_input(
                        "Nome do aluno"
                    )

                    cpf = st.text_input(
                        "CPF"
                    )

                    data_nascimento = st.text_input(
                        "Data de nascimento",
                        placeholder="DD/MM/AAAA"
                    )

                with col_cad_2:
                    telefone = st.text_input(
                        "Telefone"
                    )

                    endereco = st.text_input(
                        "Endereço"
                    )

                    tabela_preco = st.selectbox(
                        "Tabela de preço",
                        [
                            "Antigo",
                            "Novo"
                        ]
                    )

                turma = st.selectbox(
                    "Turma",
                    list(opcoes_turmas.keys())
                )

                cadastrar = st.form_submit_button(
                    "✅ Cadastrar aluno",
                    use_container_width=True
                )

                if cadastrar:
                    turma_id = opcoes_turmas[turma]

                    if nome.strip() == "":
                        st.warning(
                            "Digite o nome do aluno."
                        )

                    else:
                        cursor.execute("""
                            SELECT
                                t.limite_alunos,
                                COUNT(a.id)
                            FROM turmas t
                            LEFT JOIN alunos a
                                ON a.turma_id = t.id
                            WHERE t.id = ?
                            GROUP BY
                                t.id,
                                t.limite_alunos
                        """, (
                            turma_id,
                        ))

                        dados_vaga = cursor.fetchone()

                        limite_turma = (
                            dados_vaga[0] or 0
                        )

                        alunos_na_turma = (
                            dados_vaga[1] or 0
                        )

                        if alunos_na_turma >= limite_turma:
                            st.markdown(
                                """
                                <div style="
                                    position: fixed;
                                    top: 50%;
                                    left: 50%;
                                    transform: translate(-50%, -50%);
                                    z-index: 999999;
                                    width: 520px;
                                    max-width: 80%;
                                    background: white;
                                    border-radius: 18px;
                                    padding: 18px;
                                    box-shadow: 0 12px 40px rgba(0,0,0,0.28);
                                ">
                                    <div style="
                                        background-color: #fde8e8;
                                        color: #c62828;
                                        border-radius: 12px;
                                        padding: 22px;
                                        text-align: center;
                                        font-size: 20px;
                                        font-weight: 700;
                                    ">
                                        ❌ Esta turma está lotada.<br>
                                        Escolha outra turma.
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True
                            )

                        else:
                            cursor.execute("""
                                INSERT INTO alunos
                                (
                                    nome,
                                    telefone,
                                    cpf,
                                    endereco,
                                    data_nascimento,
                                    turma,
                                    turma_id,
                                    tabela_preco
                                )
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """, (
                                nome,
                                telefone,
                                cpf,
                                endereco,
                                data_nascimento,
                                turma,
                                turma_id,
                                tabela_preco
                            ))

                            conn.commit()

                            st.success(
                                f"Aluno {nome} cadastrado com sucesso!"
                            )
    # =========================
    # ABA 2 - LISTA DE ALUNOS
    # =========================
    with aba_lista:
        st.subheader("Alunos cadastrados")

        cursor.execute("""
            SELECT
                id,
                nome,
                telefone,
                cpf,
                endereco,
                data_nascimento,
                turma,
                tabela_preco
            FROM alunos
            ORDER BY nome
        """)

        alunos = cursor.fetchall()

        if len(alunos) == 0:
            st.info(
                "Nenhum aluno cadastrado ainda."
            )

        else:
            colunas = st.columns(
                [1, 2, 2, 2, 3, 2, 3, 2]
            )

            titulos = [
                "ID",
                "Nome",
                "Telefone",
                "CPF",
                "Endereço",
                "Nascimento",
                "Turma",
                "Tabela"
            ]

            for coluna, titulo in zip(
                colunas,
                titulos
            ):
                coluna.markdown(
                    f"**{titulo}**"
                )

            for aluno in alunos:
                colunas = st.columns(
                    [1, 2, 2, 2, 3, 2, 3, 2]
                )

                colunas[0].write(aluno[0])

                if colunas[1].button(
                    f"👤 {aluno[1]}",
                    key=f"historico_lista_aluno_{aluno[0]}",
                    use_container_width=True
                ):
                    abrir_historico_aluno(
                        aluno[0]
                    )

                colunas[2].write(aluno[2])
                colunas[3].write(aluno[3])
                colunas[4].write(aluno[4])
                colunas[5].write(aluno[5])
                colunas[6].write(aluno[6])
                colunas[7].write(
                    aluno[7] or "Antigo"
                )

    # =========================
    # ABA 3 - EDITAR / EXCLUIR
    # =========================
    with aba_edicao:
        st.subheader(
            "Editar ou excluir aluno"
        )

        cursor.execute("""
            SELECT id, nome
            FROM alunos
            ORDER BY nome
        """)

        alunos_edicao = cursor.fetchall()

        if len(alunos_edicao) == 0:
            st.info(
                "Nenhum aluno disponível para edição."
            )

        else:
            opcoes_edicao = {
                f"{aluno[1]} - ID {aluno[0]}": aluno[0]
                for aluno in alunos_edicao
            }

            lista_alunos_edicao = (
                [""]
                + list(opcoes_edicao.keys())
            )

            aluno_selecionado = st.selectbox(
                "Selecione o aluno",
                lista_alunos_edicao,
                index=0,
                key="aluno_edicao"
            )

            if aluno_selecionado == "":
                st.info(
                    "Digite ou selecione um aluno para editar."
                )

            else:
                aluno_id_edicao = opcoes_edicao[
                    aluno_selecionado
                ]

                cursor.execute("""
                    SELECT
                        nome,
                        telefone,
                        cpf,
                        endereco,
                        data_nascimento,
                        turma,
                        turma_id,
                        tabela_preco
                    FROM alunos
                    WHERE id = ?
                """, (
                    aluno_id_edicao,
                ))

                dados_aluno = cursor.fetchone()

                col_edit_1, col_edit_2 = st.columns(2)

                with col_edit_1:
                    novo_nome = st.text_input(
                        "Nome",
                        value=dados_aluno[0] or "",
                        key=f"editar_nome_{aluno_id_edicao}"
                    )

                    novo_cpf = st.text_input(
                        "CPF",
                        value=dados_aluno[2] or "",
                        key=f"editar_cpf_{aluno_id_edicao}"
                    )

                    nova_data_nascimento = st.text_input(
                        "Data de nascimento",
                        value=dados_aluno[4] or "",
                        placeholder="DD/MM/AAAA",
                        key=f"editar_nascimento_{aluno_id_edicao}"
                    )

                with col_edit_2:
                    novo_telefone = st.text_input(
                        "Telefone",
                        value=dados_aluno[1] or "",
                        key=f"editar_telefone_{aluno_id_edicao}"
                    )

                    novo_endereco = st.text_input(
                        "Endereço",
                        value=dados_aluno[3] or "",
                        key=f"editar_endereco_{aluno_id_edicao}"
                    )

                opcoes_tabela = [
                    "Antigo",
                    "Novo"
                ]

                tabela_atual = dados_aluno[7]

                if tabela_atual in opcoes_tabela:
                    indice_tabela = (
                        opcoes_tabela.index(
                            tabela_atual
                        )
                    )
                else:
                    indice_tabela = 0

                nova_tabela_preco = st.selectbox(
                    "Tabela de preço",
                    opcoes_tabela,
                    index=indice_tabela,
                    key=(
                        f"editar_tabela_preco_"
                        f"{aluno_id_edicao}"
                    )
                )

                cursor.execute("""
                    SELECT id, dias, horario
                    FROM turmas
                    ORDER BY dias, horario
                """)

                turmas_edicao = cursor.fetchall()

                if len(turmas_edicao) == 0:
                    st.warning(
                        "Nenhuma turma cadastrada."
                    )

                else:
                    opcoes_turmas_edicao = {
                        f"{t[1]} - {t[2]}": t[0]
                        for t in turmas_edicao
                    }

                    nomes_turmas = list(
                        opcoes_turmas_edicao.keys()
                    )

                    turma_atual = dados_aluno[5]

                    if turma_atual in nomes_turmas:
                        indice_turma = (
                            nomes_turmas.index(
                                turma_atual
                            )
                        )
                    else:
                        indice_turma = 0

                    nova_turma = st.selectbox(
                        "Turma",
                        nomes_turmas,
                        index=indice_turma,
                        key=(
                            f"editar_turma_"
                            f"{aluno_id_edicao}"
                        )
                    )

                    nova_turma_id = (
                        opcoes_turmas_edicao[
                            nova_turma
                        ]
                    )

                    col_editar, col_excluir = (
                        st.columns(2)
                    )

                    if col_editar.button(
                        "Salvar alterações",
                        key=(
                            f"salvar_edicao_aluno_"
                            f"{aluno_id_edicao}"
                        )
                    ):

                        turma_id_atual = (
                            dados_aluno[6]
                        )

                        # =========================
                        # SE ESTIVER MUDANDO DE TURMA
                        # =========================
                        if (
                            nova_turma_id
                            != turma_id_atual
                        ):
                            cursor.execute("""
                                SELECT
                                    t.limite_alunos,
                                    COUNT(a.id)
                                FROM turmas t
                                LEFT JOIN alunos a
                                    ON a.turma_id = t.id
                                WHERE t.id = ?
                                GROUP BY
                                    t.id,
                                    t.limite_alunos
                            """, (
                                nova_turma_id,
                            ))

                            dados_vaga = (
                                cursor.fetchone()
                            )

                            if dados_vaga:
                                limite_turma = (
                                    dados_vaga[0]
                                    or 0
                                )

                                alunos_na_turma = (
                                    dados_vaga[1]
                                    or 0
                                )

                            else:
                                limite_turma = 0
                                alunos_na_turma = 0

                            if (
                                alunos_na_turma
                                >= limite_turma
                            ):
                                st.markdown(
                                    """
                                    <div style="
                                        position: fixed;
                                        top: 50%;
                                        left: 50%;
                                        transform: translate(-50%, -50%);
                                        z-index: 999999;
                                        width: 520px;
                                        max-width: 80%;
                                        background: white;
                                        border-radius: 18px;
                                        padding: 18px;
                                        box-shadow: 0 12px 40px rgba(0,0,0,0.28);
                                    ">
                                        <div style="
                                            background-color: #fde8e8;
                                            color: #c62828;
                                            border-radius: 12px;
                                            padding: 22px;
                                            text-align: center;
                                            font-size: 20px;
                                            font-weight: 700;
                                        ">
                                            ❌ Esta turma está lotada.<br>
                                            Escolha outra turma.
                                        </div>
                                    </div>
                                    """,
                                    unsafe_allow_html=True
                                )

                            else:
                                cursor.execute("""
                                    UPDATE alunos
                                    SET
                                        nome = ?,
                                        telefone = ?,
                                        cpf = ?,
                                        endereco = ?,
                                        data_nascimento = ?,
                                        turma = ?,
                                        turma_id = ?,
                                        tabela_preco = ?
                                    WHERE id = ?
                                """, (
                                    novo_nome,
                                    novo_telefone,
                                    novo_cpf,
                                    novo_endereco,
                                    nova_data_nascimento,
                                    nova_turma,
                                    nova_turma_id,
                                    nova_tabela_preco,
                                    aluno_id_edicao
                                ))

                                conn.commit()

                                st.success(
                                    "Aluno atualizado com sucesso!"
                                )
                        # =========================
                        # CONTINUA NA MESMA TURMA
                        # =========================
                        else:
                            cursor.execute("""
                                UPDATE alunos
                                SET
                                    nome = ?,
                                    telefone = ?,
                                    cpf = ?,
                                    endereco = ?,
                                    data_nascimento = ?,
                                    turma = ?,
                                    turma_id = ?,
                                    tabela_preco = ?
                                WHERE id = ?
                            """, (
                                novo_nome,
                                novo_telefone,
                                novo_cpf,
                                novo_endereco,
                                nova_data_nascimento,
                                nova_turma,
                                nova_turma_id,
                                nova_tabela_preco,
                                aluno_id_edicao
                            ))

                            conn.commit()

                            st.success(
                                "Aluno atualizado com sucesso!"
                            )

                    if col_excluir.button(
                        "Excluir aluno",
                        key=(
                            f"excluir_aluno_"
                            f"{aluno_id_edicao}"
                        )
                    ):
                        cursor.execute("""
                            DELETE FROM alunos
                            WHERE id = ?
                        """, (
                            aluno_id_edicao,
                        ))

                        conn.commit()

                        st.success(
                            "Aluno excluído com sucesso!"
                        )

                        st.rerun()
    # =========================
    # TRANCAR / DESTRANCAR MATRÍCULA
    # =========================
    with aba_trancamento:
        st.subheader("🔒 Trancar / Destrancar matrícula")

        st.caption(
            "Durante o trancamento o aluno não entra na chamada e "
            "a vaga fica temporariamente disponível para reposições. "
            "A vaga fixa continua pertencendo ao aluno."
        )

        col_novo_trancamento, col_trancados = st.columns(2)

        # -------------------------
        # NOVO TRANCAMENTO
        # -------------------------
        with col_novo_trancamento:
            with st.container(border=True):
                st.markdown("### 🔒 Novo trancamento")

                cursor.execute("""
                    SELECT
                        a.id,
                        a.nome,
                        a.turma_id,
                        t.dias,
                        t.horario
                    FROM alunos a
                    INNER JOIN turmas t
                        ON t.id = a.turma_id
                    WHERE NOT EXISTS (
                        SELECT 1
                        FROM trancamentos_matricula tm
                        WHERE tm.aluno_id = a.id
                        AND tm.status = 'Ativo'
                    )
                    ORDER BY a.nome
                """)

                alunos_para_trancar = cursor.fetchall()

                opcoes_trancar = {
                    f"{a[1]} | {a[3]} - {a[4]}": a
                    for a in alunos_para_trancar
                }

                aluno_trancar_label = st.selectbox(
                    "Aluno",
                    list(opcoes_trancar.keys()),
                    index=None,
                    placeholder="Selecione o aluno",
                    key="aluno_trancar_matricula"
                )

                data_inicio_trancamento = st.date_input(
                    "Início do trancamento",
                    value=date.today(),
                    key="inicio_trancamento_matricula"
                )

                data_fim_trancamento = st.date_input(
                    "Previsão de retorno",
                    value=date.today() + timedelta(days=15),
                    min_value=data_inicio_trancamento,
                    key="fim_trancamento_matricula"
                )

                garantia_ate_novo = (
                    data_inicio_trancamento
                    + timedelta(days=30)
                )

                st.info(
                    "🛡️ A vaga estará garantida sem mensalidade até "
                    f"{garantia_ate_novo.strftime('%d/%m/%Y')}."
                )

                if data_fim_trancamento > garantia_ate_novo:
                    st.warning(
                        "⚠️ O período informado ultrapassa os 30 dias "
                        "de garantia. Depois dessa data será necessário "
                        "confirmar a mensalidade para manter a vaga."
                    )

                observacao_trancamento = st.text_input(
                    "Observação",
                    placeholder="Opcional",
                    key="observacao_trancamento"
                )

                if st.button(
                    "🔒 Trancar matrícula",
                    key="confirmar_trancamento_matricula",
                    use_container_width=True
                ):
                    if aluno_trancar_label is None:
                        st.warning("Selecione o aluno.")
                    else:
                        dados_trancar = opcoes_trancar[
                            aluno_trancar_label
                        ]

                        cursor.execute("""
                            INSERT INTO trancamentos_matricula
                            (
                                aluno_id,
                                turma_id,
                                data_inicio,
                                data_fim_prevista,
                                garantia_ate,
                                observacao,
                                status
                            )
                            VALUES (?, ?, ?, ?, ?, ?, 'Ativo')
                        """, (
                            dados_trancar[0],
                            dados_trancar[2],
                            str(data_inicio_trancamento),
                            str(data_fim_trancamento),
                            str(garantia_ate_novo),
                            observacao_trancamento
                        ))

                        conn.commit()

                        st.success(
                            "✅ Matrícula trancada. A vaga temporária "
                            "já poderá ser usada no mapa de reposições."
                        )
                        st.rerun()

        # -------------------------
        # TRANCAMENTOS ATIVOS
        # -------------------------
        with col_trancados:
            with st.container(border=True):
                st.markdown("### 🔐 Matrículas trancadas")

                cursor.execute("""
                    SELECT
                        tm.id,
                        tm.aluno_id,
                        a.nome,
                        tm.data_inicio,
                        tm.data_fim_prevista,
                        tm.garantia_ate,
                        tm.vaga_mantida_ate,
                        t.dias,
                        t.horario
                    FROM trancamentos_matricula tm
                    INNER JOIN alunos a
                        ON a.id = tm.aluno_id
                    INNER JOIN turmas t
                        ON t.id = tm.turma_id
                    WHERE tm.status = 'Ativo'
                    ORDER BY tm.data_inicio, a.nome
                """)

                trancamentos_ativos = cursor.fetchall()

                if not trancamentos_ativos:
                    st.caption(
                        "Nenhuma matrícula trancada no momento."
                    )
                else:
                    for trancamento in trancamentos_ativos:
                        (
                            trancamento_id,
                            aluno_id_trancado,
                            nome_trancado,
                            inicio_trancado,
                            fim_trancado,
                            garantia_trancado,
                            mantida_ate_trancado,
                            dias_trancado,
                            horario_trancado
                        ) = trancamento

                        protegida_ate = (
                            mantida_ate_trancado
                            if (
                                mantida_ate_trancado
                                and mantida_ate_trancado > garantia_trancado
                            )
                            else garantia_trancado
                        )

                        with st.expander(
                            f"🔒 {nome_trancado} | "
                            f"{dias_trancado} - {horario_trancado}",
                            expanded=False
                        ):
                            st.write(
                                f"**Início:** "
                                f"{inicio_trancado.strftime('%d/%m/%Y')}"
                            )

                            if fim_trancado:
                                st.write(
                                    f"**Previsão de retorno:** "
                                    f"{fim_trancado.strftime('%d/%m/%Y')}"
                                )

                            st.write(
                                f"**Vaga protegida até:** "
                                f"{protegida_ate.strftime('%d/%m/%Y')}"
                            )

                            if date.today() > protegida_ate:
                                st.error(
                                    "⚠️ O prazo de garantia da vaga terminou. "
                                    "É necessário confirmar a mensalidade "
                                    "para continuar mantendo a vaga."
                                )

                                if st.button(
                                    "💳 Confirmar mensalidade e manter vaga +30 dias",
                                    key=(
                                        f"manter_vaga_trancada_"
                                        f"{trancamento_id}"
                                    ),
                                    use_container_width=True
                                ):
                                    nova_manutencao_ate = (
                                        date.today()
                                        + timedelta(days=30)
                                    )

                                    cursor.execute("""
                                        UPDATE trancamentos_matricula
                                        SET vaga_mantida_ate = ?
                                        WHERE id = ?
                                        AND status = 'Ativo'
                                    """, (
                                        str(nova_manutencao_ate),
                                        trancamento_id
                                    ))

                                    conn.commit()
                                    st.rerun()
                            else:
                                dias_restantes_garantia = (
                                    protegida_ate - date.today()
                                ).days

                                st.success(
                                    f"✅ Vaga garantida por mais "
                                    f"{dias_restantes_garantia} dia(s)."
                                )

                            if st.button(
                                "🔓 Destrancar agora",
                                key=(
                                    f"destrancar_matricula_"
                                    f"{trancamento_id}"
                                ),
                                use_container_width=True
                            ):
                                cursor.execute("""
                                    UPDATE trancamentos_matricula
                                    SET
                                        status = 'Destrancado',
                                        data_destrancamento = ?
                                    WHERE id = ?
                                    AND status = 'Ativo'
                                """, (
                                    str(date.today()),
                                    trancamento_id
                                ))

                                conn.commit()

                                st.success(
                                    "✅ Matrícula destrancada. "
                                    "O aluno volta às chamadas imediatamente."
                                )
                                st.rerun()

        with st.expander(
            "📚 Histórico de trancamentos",
            expanded=False
        ):
            cursor.execute("""
                SELECT
                    a.nome,
                    tm.data_inicio,
                    tm.data_fim_prevista,
                    tm.data_destrancamento,
                    tm.status,
                    tm.garantia_ate,
                    tm.vaga_mantida_ate
                FROM trancamentos_matricula tm
                INNER JOIN alunos a
                    ON a.id = tm.aluno_id
                ORDER BY tm.id DESC
            """)

            historico_trancamentos = cursor.fetchall()

            if not historico_trancamentos:
                st.caption("Nenhum trancamento registrado.")
            else:
                for registro_trancamento in historico_trancamentos:
                    nome_hist = registro_trancamento[0]
                    inicio_hist = registro_trancamento[1]
                    fim_hist = registro_trancamento[2]
                    destrancado_hist = registro_trancamento[3]
                    status_hist = registro_trancamento[4]

                    texto_hist = (
                        f"**{nome_hist}** — "
                        f"{inicio_hist.strftime('%d/%m/%Y')}"
                    )

                    if fim_hist:
                        texto_hist += (
                            f" a {fim_hist.strftime('%d/%m/%Y')}"
                        )

                    texto_hist += f" | {status_hist}"

                    if destrancado_hist:
                        texto_hist += (
                            f" em "
                            f"{destrancado_hist.strftime('%d/%m/%Y')}"
                        )

                    st.write(texto_hist)

    # =========================
    # ABA 5 - HISTÓRICO DO ALUNO
    # =========================
    with aba_historico_aluno:
        st.subheader("Histórico do aluno")

        cursor.execute("""
            SELECT id, nome
            FROM alunos
            ORDER BY nome
        """)

        alunos_historico = cursor.fetchall()

        if len(alunos_historico) == 0:
            st.info("Nenhum aluno cadastrado.")

        else:
            opcoes_historico = {
                f"{aluno[1]} - ID {aluno[0]}": aluno[0]
                for aluno in alunos_historico
            }

            lista_historico = list(
                opcoes_historico.keys()
            )

            historico_direto_id = st.session_state.get(
                "historico_aluno_direto_id"
            )

            indice_historico = None

            if historico_direto_id:
                for indice_opcao, opcao_hist in enumerate(
                    lista_historico
                ):
                    if (
                        opcoes_historico.get(
                            opcao_hist
                        ) == historico_direto_id
                    ):
                        indice_historico = indice_opcao
                        break

            aluno_historico_selecionado = st.selectbox(
                "Selecione ou pesquise o aluno",
                lista_historico,
                index=indice_historico,
                placeholder="Digite ou selecione um aluno"
            )

            # O ID direto serve apenas para abrir o histórico
            # quando o usuário clica no nome em outra tela.
            # Depois disso, o seletor volta ao comportamento normal.
            if historico_direto_id:
                st.session_state.pop(
                    "historico_aluno_direto_id",
                    None
                )

            if aluno_historico_selecionado is None:
                st.info(
                    "Digite ou selecione um aluno para consultar o histórico."
                )

            else:
                aluno_id_historico = opcoes_historico[
                    aluno_historico_selecionado
                ]

                # =========================
                # DADOS DA TURMA ATUAL
                # =========================
                cursor.execute("""
                    SELECT
                        turmas.dias,
                        turmas.horario
                    FROM alunos
                    LEFT JOIN turmas
                        ON alunos.turma_id = turmas.id
                    WHERE alunos.id = ?
                """, (
                    aluno_id_historico,
                ))

                turma_historico = cursor.fetchone()

                if turma_historico:
                    dias_turma_historico = turma_historico[0]
                    horario_turma_historico = turma_historico[1]
                else:
                    dias_turma_historico = None
                    horario_turma_historico = None

                # =========================
                # DIAS SEM AULA
                # =========================
                dias_sem_aula_historico = calendario_sem_aula()

                # =========================
                # PAGAMENTOS / CICLOS
                # =========================
                cursor.execute("""
                    SELECT
                        id,
                        valor,
                        data_pagamento,
                        data_inicio_ciclo,
                        forma_pagamento,
                        status,
                        plano,
                        valor_taxa,
                        valor_liquido
                    FROM financeiro
                    WHERE aluno_id = ?
                    ORDER BY
                        COALESCE(
                            data_inicio_ciclo,
                            data_pagamento
                        ) DESC,
                        id DESC
                """, (
                    aluno_id_historico,
                ))

                pagamentos_aluno = cursor.fetchall()

                if len(pagamentos_aluno) == 0:
                    st.warning(
                        "Este aluno ainda não possui ciclos registrados."
                    )

                else:
                    # =========================
                    # CICLO ATUAL
                    # =========================
                    ultimo_pagamento = pagamentos_aluno[0]
                    
                    plano_atual = (
                        ultimo_pagamento[6]
                        or "8 aulas"
                    )

                    if "24" in str(plano_atual):
                        total_aulas_plano = 24
                    else:
                        total_aulas_plano = 8

                    data_inicio_ciclo_atual = (
                        ultimo_pagamento[3]
                        or ultimo_pagamento[2]
                    )     
                
                    cursor.execute("""
                        SELECT COUNT(*)
                        FROM presencas p
                        WHERE p.aluno_id = ?
                        AND p.data >= ?
                        AND (
                            p.status = 'Presente'

                            OR (
                                p.status = 'Reposição'
                                AND EXISTS (
                                    SELECT 1
                                    FROM reposicoes r
                                    WHERE r.aluno_id = p.aluno_id
                                    AND r.data_reposicao = p.data
                                    AND r.turma_reposicao_id = p.turma_id
                                    AND r.status = 'Realizada'
                                    AND r.data_falta >= ?
                                )
                            )

                            OR (
                                p.status = 'Falta'
                                AND NOT EXISTS (
                                    SELECT 1
                                    FROM reposicoes r
                                    WHERE r.aluno_id = p.aluno_id
                                    AND r.data_falta = p.data
                                    AND r.direito_reposicao = 'Sim'
                                    AND r.status IN (
                                        'Pendente',
                                        'Agendada',
                                        'Realizada'
                                    )
                                )
                            )
                        )
                    """, (
                        aluno_id_historico,
                        data_inicio_ciclo_atual,
                        data_inicio_ciclo_atual
                    ))
                    aulas_utilizadas = (
                        cursor.fetchone()[0]
                        or 0
                    )

                    aulas_restantes = (
                        total_aulas_plano
                        - aulas_utilizadas
                    )

                    if aulas_restantes < 0:
                        aulas_restantes = 0

                    st.subheader("💳 Situação atual")

                    col1, col2, col3 = st.columns(3)

                    col1.metric(
                        "Plano",
                        plano_atual
                    )

                    col2.metric(
                        "Aulas utilizadas",
                        aulas_utilizadas
                    )

                    col3.metric(
                        "Aulas restantes",
                        aulas_restantes
                    )

                    # =========================
                    # RESUMO FINANCEIRO DO ALUNO
                    # =========================
                    total_pago_aluno = sum(
                        float(p[8] or p[1] or 0)
                        for p in pagamentos_aluno
                        if (p[5] or "") == "Pago"
                    )

                    total_pendente_aluno = sum(
                        float(p[1] or 0)
                        for p in pagamentos_aluno
                        if (p[5] or "") == "Pendente"
                    )

                    total_taxas_aluno = sum(
                        float(p[7] or 0)
                        for p in pagamentos_aluno
                        if (p[5] or "") == "Pago"
                    )

                    st.markdown("### 💰 Financeiro do aluno")

                    col_fin1, col_fin2, col_fin3 = st.columns(3)

                    col_fin1.metric(
                        "Total recebido",
                        f"R$ {total_pago_aluno:.2f}"
                    )

                    col_fin2.metric(
                        "Total pendente",
                        f"R$ {total_pendente_aluno:.2f}"
                    )

                    col_fin3.metric(
                        "Taxas acumuladas",
                        f"R$ {total_taxas_aluno:.2f}"
                    )

                    # =========================
                    # HISTÓRICO COMPLETO DE AULAS
                    # =========================
                    st.markdown(
                        "### 📚 Histórico completo de aulas"
                    )

                    cursor.execute("""
                        SELECT
                            data,
                            status
                        FROM presencas
                        WHERE aluno_id = ?
                        ORDER BY data DESC
                    """, (
                        aluno_id_historico,
                    ))

                    historico_completo = cursor.fetchall()

                    # =========================
                    # BAIXAR HISTÓRICO COMPLETO
                    # =========================
                    nome_aluno_download = (
                        aluno_historico_selecionado
                        .split(" - ID ")[0]
                    )

                    linhas_historico_download = []

                    linhas_historico_download.append(
                        "STUDIO DE PILATES - HISTÓRICO DO ALUNO"
                    )
                    linhas_historico_download.append(
                        "=" * 48
                    )
                    linhas_historico_download.append(
                        f"Aluno: {nome_aluno_download}"
                    )

                    if dias_turma_historico:
                        linhas_historico_download.append(
                            f"Turma atual: "
                            f"{dias_turma_historico} - "
                            f"{horario_turma_historico}"
                        )
                    else:
                        linhas_historico_download.append(
                            "Turma atual: Não informada"
                        )

                    linhas_historico_download.append("")
                    linhas_historico_download.append(
                        "RESUMO FINANCEIRO"
                    )
                    linhas_historico_download.append(
                        "-" * 48
                    )
                    linhas_historico_download.append(
                        f"Total recebido: "
                        f"R$ {total_pago_aluno:.2f}"
                    )
                    linhas_historico_download.append(
                        f"Total pendente: "
                        f"R$ {total_pendente_aluno:.2f}"
                    )
                    linhas_historico_download.append(
                        f"Taxas acumuladas: "
                        f"R$ {total_taxas_aluno:.2f}"
                    )

                    linhas_historico_download.append("")
                    linhas_historico_download.append(
                        "HISTÓRICO DE CICLOS"
                    )
                    linhas_historico_download.append(
                        "-" * 48
                    )

                    for numero_download, pagamento_download in enumerate(
                        pagamentos_aluno,
                        start=1
                    ):
                        valor_download = float(
                            pagamento_download[1] or 0
                        )

                        data_pag_download = (
                            pagamento_download[2]
                        )

                        inicio_download = (
                            pagamento_download[3]
                            or pagamento_download[2]
                        )

                        forma_download = (
                            pagamento_download[4]
                            or "Não informado"
                        )

                        status_download = (
                            pagamento_download[5]
                            or "Não informado"
                        )

                        plano_download = (
                            pagamento_download[6]
                            or "8 aulas"
                        )

                        taxa_download = float(
                            pagamento_download[7] or 0
                        )

                        liquido_download = (
                            float(pagamento_download[8])
                            if pagamento_download[8] is not None
                            else valor_download
                        )

                        if "24" in str(plano_download):
                            qtd_aulas_download = 24
                        else:
                            qtd_aulas_download = 8

                        fim_download = None

                        if (
                            inicio_download
                            and dias_turma_historico
                        ):
                            try:
                                inicio_obj_download = (
                                    datetime.strptime(
                                        str(inicio_download),
                                        "%Y-%m-%d"
                                    ).date()
                                )

                                fim_download = calcular_fim_ciclo(
                                    inicio_obj_download,
                                    dias_turma_historico,
                                    qtd_aulas_download,
                                    dias_sem_aula_historico,
                                    antecipacoes_realizadas_no_fechamento(aluno_id_historico, dias_sem_aula_historico)
                                )
                            except Exception:
                                fim_download = None

                        try:
                            pag_formatado_download = (
                                datetime.strptime(
                                    str(data_pag_download),
                                    "%Y-%m-%d"
                                ).strftime("%d/%m/%Y")
                                if data_pag_download
                                else "Não informado"
                            )
                        except Exception:
                            pag_formatado_download = str(
                                data_pag_download or "Não informado"
                            )

                        try:
                            inicio_formatado_download = (
                                datetime.strptime(
                                    str(inicio_download),
                                    "%Y-%m-%d"
                                ).strftime("%d/%m/%Y")
                                if inicio_download
                                else "Não informado"
                            )
                        except Exception:
                            inicio_formatado_download = str(
                                inicio_download or "Não informado"
                            )

                        fim_formatado_download = (
                            fim_download.strftime("%d/%m/%Y")
                            if fim_download
                            else "Não calculado"
                        )

                        identificacao_download = (
                            "Ciclo atual"
                            if numero_download == 1
                            else (
                                f"Ciclo anterior "
                                f"{numero_download - 1}"
                            )
                        )

                        linhas_historico_download.append("")
                        linhas_historico_download.append(
                            f"{identificacao_download} - "
                            f"{plano_download}"
                        )
                        linhas_historico_download.append(
                            f"Pagamento: "
                            f"{pag_formatado_download}"
                        )
                        linhas_historico_download.append(
                            f"Início do ciclo: "
                            f"{inicio_formatado_download}"
                        )
                        linhas_historico_download.append(
                            f"Fim do ciclo: "
                            f"{fim_formatado_download}"
                        )
                        linhas_historico_download.append(
                            f"Valor bruto: "
                            f"R$ {valor_download:.2f}"
                        )
                        linhas_historico_download.append(
                            f"Taxa: "
                            f"R$ {taxa_download:.2f}"
                        )
                        linhas_historico_download.append(
                            f"Valor líquido: "
                            f"R$ {liquido_download:.2f}"
                        )
                        linhas_historico_download.append(
                            f"Forma de pagamento: "
                            f"{forma_download}"
                        )
                        linhas_historico_download.append(
                            f"Status: {status_download}"
                        )

                    linhas_historico_download.append("")
                    linhas_historico_download.append(
                        "HISTÓRICO DE AULAS"
                    )
                    linhas_historico_download.append(
                        "-" * 48
                    )

                    if len(historico_completo) == 0:
                        linhas_historico_download.append(
                            "Nenhuma aula registrada."
                        )
                    else:
                        for registro_download in historico_completo:
                            try:
                                data_aula_download = (
                                    datetime.strptime(
                                        str(
                                            registro_download[0]
                                        ),
                                        "%Y-%m-%d"
                                    ).strftime("%d/%m/%Y")
                                )
                            except Exception:
                                data_aula_download = str(
                                    registro_download[0]
                                )

                            linhas_historico_download.append(
                                f"{data_aula_download} - "
                                f"{registro_download[1]}"
                            )

                    conteudo_historico_download = (
                        "\n".join(
                            linhas_historico_download
                        )
                    )

                    nome_arquivo_download = (
                        "historico_"
                        + nome_aluno_download
                        .lower()
                        .replace(" ", "_")
                        .replace("/", "_")
                        + ".txt"
                    )

                    st.download_button(
                        "⬇️ Baixar histórico completo",
                        data=conteudo_historico_download.encode(
                            "utf-8"
                        ),
                        file_name=nome_arquivo_download,
                        mime="text/plain",
                        key=(
                            f"baixar_historico_"
                            f"{aluno_id_historico}"
                        ),
                        use_container_width=True
                    )

                    if len(historico_completo) == 0:
                        st.caption(
                            "Nenhuma aula registrada para este aluno."
                        )

                    else:
                        for registro in historico_completo:
                            data_registro = datetime.strptime(
                                str(registro[0]),
                                "%Y-%m-%d"
                            ).strftime("%d/%m/%Y")

                            status_registro = registro[1]

                            st.write(
                                f"**{data_registro}** — "
                                f"{status_registro}"
                            )                 
                    # =========================
                    # REPOSIÇÕES REALIZADAS
                    # =========================
                    cursor.execute("""
                        SELECT
                            r.data_falta,
                            r.data_reposicao,
                            t.dias,
                            t.horario,
                            r.observacao
                        FROM reposicoes r
                        LEFT JOIN turmas t
                            ON r.turma_reposicao_id = t.id
                        WHERE r.aluno_id = ?
                        AND r.status = 'Realizada'
                        AND r.data_reposicao >= ?
                        ORDER BY r.data_reposicao DESC
                    """, (
                        aluno_id_historico,
                        data_inicio_ciclo_atual
                    ))

                    reposicoes_realizadas = cursor.fetchall()

                    if len(reposicoes_realizadas) > 0:
                        st.subheader(
                            "🔄 Reposições realizadas neste ciclo"
                        )

                        for reposicao in reposicoes_realizadas:

                            data_falta = reposicao[0]
                            data_reposicao = reposicao[1]
                            dias_reposicao = (
                                reposicao[2]
                                or "Turma não informada"
                            )
                            horario_reposicao = (
                                reposicao[3]
                                or ""
                            )

                            observacao_reposicao = (
                                reposicao[4]
                                or ""
                            )

                            st.write(
                                f"**Falta:** {data_falta} | "
                                f"**Reposição:** {data_reposicao} | "
                                f"**Turma:** {dias_reposicao} "
                                f"{horario_reposicao}"
                            )

                            if observacao_reposicao:
                                st.caption(
                                    f"Observação: {observacao_reposicao}"
                                )

                    if dias_turma_historico:
                        st.write(
                            f"**Turma atual:** "
                            f"{dias_turma_historico} - "
                            f"{horario_turma_historico}"
                        )

                    st.divider()

                    # =========================
                    # TODOS OS CICLOS
                    # =========================
                    st.subheader("📚 Histórico de ciclos")

                    for numero, pagamento in enumerate(
                        pagamentos_aluno,
                        start=1
                    ):
                        valor_historico = pagamento[1]

                        data_pagamento_historico = (
                            pagamento[2]
                        )

                        inicio_ciclo_historico = (
                            pagamento[3]
                            or pagamento[2]
                        )

                        forma_historico = (
                            pagamento[4]
                            or "Não informado"
                        )

                        status_historico = (
                            pagamento[5]
                            or "Não informado"
                        )

                        plano_historico = (
                            pagamento[6]
                            or "8 aulas"
                        )

                        taxa_historico = (
                            pagamento[7]
                            or 0
                        )

                        liquido_historico = (
                            pagamento[8]
                            if pagamento[8] is not None
                            else valor_historico
                        )

                        if "24" in str(plano_historico):
                            quantidade_aulas_historico = 24
                        else:
                            quantidade_aulas_historico = 8

                        fim_ciclo = None
                        proxima_renovacao = None

                        if (
                            inicio_ciclo_historico
                            and dias_turma_historico
                        ):
                            inicio_data = datetime.strptime(
                                inicio_ciclo_historico,
                                "%Y-%m-%d"
                            ).date()

                            fim_ciclo = calcular_fim_ciclo(
                                inicio_data,
                                dias_turma_historico,
                                quantidade_aulas_historico,
                                dias_sem_aula_historico,
                                antecipacoes_realizadas_no_fechamento(aluno_id_historico, dias_sem_aula_historico)
                            )

                            proxima_renovacao = (
                                calcular_data_renovacao(
                                    inicio_data,
                                    dias_turma_historico,
                                    quantidade_aulas_historico,
                                    dias_sem_aula_historico,
                                    antecipacoes_realizadas_no_fechamento(aluno_id_historico, dias_sem_aula_historico)
                                )
                            )

                        data_pagamento_formatada = (
                            datetime.strptime(
                                data_pagamento_historico,
                                "%Y-%m-%d"
                            ).strftime("%d/%m/%Y")
                            if data_pagamento_historico
                            else "Não informada"
                        )

                        inicio_formatado = (
                            datetime.strptime(
                                inicio_ciclo_historico,
                                "%Y-%m-%d"
                            ).strftime("%d/%m/%Y")
                            if inicio_ciclo_historico
                            else "Não informado"
                        )

                        fim_formatado = (
                            fim_ciclo.strftime("%d/%m/%Y")
                            if fim_ciclo
                            else "Não calculado"
                        )

                        periodo_ciclo = (
                            f"{inicio_formatado} a "
                            f"{fim_formatado}"
                        )

                        # Como a consulta vem do mais recente
                        # para o mais antigo, o primeiro registro
                        # é identificado como ciclo atual.
                        identificacao_ciclo = (
                            "Ciclo atual"
                            if numero == 1
                            else f"Ciclo anterior {numero - 1}"
                        )

                        with st.container(border=True):
                            st.markdown(
                                f"### 📅 {identificacao_ciclo} — "
                                f"{plano_historico}"
                            )

                            st.markdown(
                                f"**💳 Pagamento:** "
                                f"{data_pagamento_formatada}  \\n"
                                f"**▶️ Início do ciclo:** "
                                f"{inicio_formatado}  \\n"
                                f"**⏹️ Fim do ciclo:** "
                                f"{fim_formatado}"
                            )

                            st.caption(
                                f"Período do ciclo: {periodo_ciclo}"
                            )

                            if proxima_renovacao:
                                st.write(
                                    f"**🔔 Data prevista para renovação:** "
                                    f"{proxima_renovacao.strftime('%d/%m/%Y')}"
                                )

                            st.divider()

                            col_valor1, col_valor2 = st.columns(2)

                            with col_valor1:
                                st.write(
                                    f"**Valor bruto:** "
                                    f"R$ {valor_historico:.2f}"
                                )

                                st.write(
                                    f"**Forma de pagamento:** "
                                    f"{forma_historico}"
                                )

                            with col_valor2:
                                st.write(
                                    f"**Taxa:** "
                                    f"R$ {float(taxa_historico):.2f}"
                                )

                                st.write(
                                    f"**Valor líquido:** "
                                    f"R$ {float(liquido_historico):.2f}"
                                )

                            st.write(
                                f"**Status:** "
                                f"{status_historico}"
                            )
elif menu == "📅 Turmas":
    st.title("Turmas")

    aba_alunos_turma, aba_cadastro, aba_lista, aba_edicao = st.tabs(
    [
        "👥 Alunos da turma",
        "➕ Cadastrar",
        "📋 Turmas cadastradas",
        "✏️ Editar / Excluir"
    ]
)

    # =========================
    # ABA 1 - CADASTRAR
    # =========================
    with aba_cadastro:
        st.subheader("Cadastrar turma")

        dias = st.selectbox(
            "Dias da turma",
            [
                "Segunda e Quinta",
                "Terça e Sexta",
                "Quarta e Sábado"
            ],
            key="cadastro_dias_turma"
        )

        horario = st.text_input(
            "Horário",
            placeholder="Exemplo: 06h",
            key="cadastro_horario_turma"
        )

        cursor.execute("""
            SELECT id, nome
            FROM instrutores
            ORDER BY nome
        """)

        instrutores_cadastrados = cursor.fetchall()

        if len(instrutores_cadastrados) == 0:
            st.warning(
                "Cadastre um instrutor antes de cadastrar a turma."
            )
            instrutor = None

        else:
            opcoes_instrutores = [
                instrutor[1]
                for instrutor in instrutores_cadastrados
            ]

            instrutor = st.selectbox(
                "Instrutor",
                opcoes_instrutores,
                key="cadastro_instrutor_turma"
            )

        limite_alunos = st.number_input(
            "Limite de alunos",
            min_value=1,
            max_value=10,
            value=4,
            key="cadastro_limite_turma"
        )

        if st.button(
            "Cadastrar turma",
            key="botao_cadastrar_turma"
        ):
            if instrutor is None:
                st.warning(
                    "Cadastre um instrutor primeiro."
                )

            elif horario.strip() == "":
                st.warning(
                    "Digite o horário da turma."
                )

            else:
                cursor.execute("""
                    INSERT INTO turmas
                    (
                        dias,
                        horario,
                        instrutor,
                        limite_alunos
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    dias,
                    horario,
                    instrutor,
                    limite_alunos
                ))

                conn.commit()

                st.success(
                    "Turma cadastrada com sucesso!"
                )

    # =========================
    # ABA 2 - TURMAS CADASTRADAS
    # =========================
    with aba_lista:
        st.subheader("Turmas cadastradas")

        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos,
                COUNT(a.id) AS alunos_cadastrados
            FROM turmas t
            LEFT JOIN alunos a
                ON a.turma_id = t.id
            GROUP BY
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos
            ORDER BY
                t.dias,
                t.horario
        """)

        turmas = cursor.fetchall()

        if len(turmas) == 0:
            st.info(
                "Nenhuma turma cadastrada ainda."
            )

        else:
            colunas = st.columns(
                [1, 2, 1, 2, 1, 1, 1]
            )

            titulos = [
                "ID",
                "Dias",
                "Horário",
                "Instrutor",
                "Limite",
                "Alunos",
                "Vagas"
            ]

            for coluna, titulo in zip(
                colunas,
                titulos
            ):
                coluna.markdown(
                    f"**{titulo}**"
                )

            for turma in turmas:
                vagas = turma[4] - turma[5]

                colunas = st.columns(
                    [1, 2, 1, 2, 1, 1, 1]
                )

                colunas[0].write(turma[0])
                colunas[1].write(turma[1])
                colunas[2].write(turma[2])
                colunas[3].write(turma[3])
                colunas[4].write(turma[4])
                colunas[5].write(turma[5])
                colunas[6].write(vagas)

    # =========================
    # ABA 3 - EDITAR / EXCLUIR
    # =========================
    with aba_edicao:
        st.subheader("Editar ou excluir turma")

        cursor.execute("""
            SELECT
                id,
                dias,
                horario,
                instrutor,
                limite_alunos
            FROM turmas
            ORDER BY dias, horario
        """)

        turmas_edicao = cursor.fetchall()

        if len(turmas_edicao) == 0:
            st.info(
                "Nenhuma turma disponível para edição."
            )

        else:
            opcoes_turmas = {
                f"{t[1]} - {t[2]} - ID {t[0]}": t[0]
                for t in turmas_edicao
            }

            turma_selecionada = st.selectbox(
                "Selecione a turma",
                list(opcoes_turmas.keys()),
                key="turma_edicao"
            )

            turma_id_edicao = opcoes_turmas[
                turma_selecionada
            ]

            cursor.execute("""
                SELECT
                    dias,
                    horario,
                    instrutor,
                    limite_alunos
                FROM turmas
                WHERE id = ?
            """, (
                turma_id_edicao,
            ))

            dados_turma = cursor.fetchone()

            dias_opcoes = [
                "Segunda e Quinta",
                "Terça e Sexta",
                "Quarta e Sábado"
            ]

            if dados_turma[0] in dias_opcoes:
                indice_dias = dias_opcoes.index(
                    dados_turma[0]
                )
            else:
                indice_dias = 0

            novos_dias = st.selectbox(
    "Dias",
    dias_opcoes,
    index=indice_dias,
    key=f"editar_dias_turma_{turma_id_edicao}"
)

            novo_horario = st.text_input(
    "Horário",
    value=dados_turma[1] or "",
    key=f"editar_horario_turma_{turma_id_edicao}"
)

            cursor.execute("""
                SELECT nome
                FROM instrutores
                ORDER BY nome
            """)

            instrutores_edicao = cursor.fetchall()

            nomes_instrutores = [
                i[0]
                for i in instrutores_edicao
            ]

            instrutor_atual = dados_turma[2]

            if instrutor_atual in nomes_instrutores:
                indice_instrutor = nomes_instrutores.index(
                    instrutor_atual
                )
            else:
                indice_instrutor = 0

            if len(nomes_instrutores) > 0:
                novo_instrutor = st.selectbox(
    "Instrutor",
    nomes_instrutores,
    index=indice_instrutor,
    key=f"editar_instrutor_turma_{turma_id_edicao}"
)
            else:
                novo_instrutor = ""

            novo_limite = st.number_input(
    "Limite de alunos",
    min_value=1,
    max_value=10,
    value=int(
        dados_turma[3] or 4
    ),
    key=f"editar_limite_turma_{turma_id_edicao}"
)

            col_salvar, col_excluir = st.columns(2)

            if col_salvar.button(
                "Salvar alterações da turma",
                key="salvar_turma"
            ):
                cursor.execute("""
                    UPDATE turmas
                    SET
                        dias = ?,
                        horario = ?,
                        instrutor = ?,
                        limite_alunos = ?
                    WHERE id = ?
                """, (
                    novos_dias,
                    novo_horario,
                    novo_instrutor,
                    novo_limite,
                    turma_id_edicao
                ))

                novo_nome_turma = (
                    f"{novos_dias} - {novo_horario}"
                )

                cursor.execute("""
                    UPDATE alunos
                    SET turma = ?
                    WHERE turma_id = ?
                """, (
                    novo_nome_turma,
                    turma_id_edicao
                ))

                conn.commit()

                st.success(
                    "Turma atualizada com sucesso!"
                )

            if col_excluir.button(
                "Excluir turma",
                key="excluir_turma"
            ):
                cursor.execute("""
                    SELECT COUNT(*)
                    FROM alunos
                    WHERE turma_id = ?
                """, (
                    turma_id_edicao,
                ))

                quantidade_alunos = cursor.fetchone()[0]

                if quantidade_alunos > 0:
                    st.error(
                        "Essa turma possui alunos cadastrados. "
                        "Troque os alunos de turma antes de excluir."
                    )

                else:
                    cursor.execute(
                        "DELETE FROM turmas WHERE id = ?",
                        (
                            turma_id_edicao,
                        )
                    )

                    conn.commit()

                    st.success(
                        "Turma excluída com sucesso!"
                    )
    # =========================
    # ABA 4 - ALUNOS DA TURMA
    # ORGANIZADO POR DIAS
    # =========================
    with aba_alunos_turma:
        st.subheader("Alunos por turma")

        st.caption(
            "Selecione um quadro de dias para visualizar as turmas e os alunos correspondentes."
        )

        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos,
                COUNT(a.id) AS total_alunos
            FROM turmas t
            LEFT JOIN alunos a
                ON a.turma_id = t.id
            GROUP BY
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos
            ORDER BY
                CASE
                    WHEN t.dias = 'Segunda e Quinta' THEN 1
                    WHEN t.dias = 'Terça e Sexta' THEN 2
                    WHEN t.dias = 'Quarta e Sábado' THEN 3
                    ELSE 4
                END,
                t.horario
        """)

        turmas_consulta = cursor.fetchall()

        if len(turmas_consulta) == 0:
            st.info("Nenhuma turma cadastrada.")

        else:
            grupos_turmas = {}

            for turma in turmas_consulta:
                dias_grupo = turma[1] or "Outros dias"
                if dias_grupo not in grupos_turmas:
                    grupos_turmas[dias_grupo] = []
                grupos_turmas[dias_grupo].append(turma)

            ordem_grupos = [
                "Segunda e Quinta",
                "Terça e Sexta",
                "Quarta e Sábado"
            ]

            grupos_ordenados = []
            for grupo in ordem_grupos:
                if grupo in grupos_turmas:
                    grupos_ordenados.append((grupo, grupos_turmas[grupo]))
            for grupo, lista_grupo in grupos_turmas.items():
                if grupo not in ordem_grupos:
                    grupos_ordenados.append((grupo, lista_grupo))

            if "grupo_turma_selecionado" not in st.session_state:
                st.session_state["grupo_turma_selecionado"] = ""

            quadros_cols = st.columns(3)

            for indice, (dias_grupo, turmas_grupo) in enumerate(grupos_ordenados):
                total_alunos_grupo = sum(int(t[5] or 0) for t in turmas_grupo)
                total_vagas_grupo = sum(
                    max(int(t[4] or 4) - int(t[5] or 0), 0)
                    for t in turmas_grupo
                )

                with quadros_cols[indice % 3]:
                    with st.container(border=True):
                        st.markdown(f"#### 📅 {dias_grupo}")
                        info_a, info_b, info_c = st.columns(3)
                        info_a.metric("Turmas", len(turmas_grupo))
                        info_b.metric("Alunos", total_alunos_grupo)
                        info_c.metric("Vagas", total_vagas_grupo)

                        if st.button(
                            "Ver informações",
                            key=f"selecionar_grupo_turma_{indice}",
                            use_container_width=True
                        ):
                            st.session_state["grupo_turma_selecionado"] = dias_grupo
                            st.rerun()

            grupo_selecionado = st.session_state.get(
                "grupo_turma_selecionado",
                ""
            )

            if grupo_selecionado in grupos_turmas:
                st.divider()
                topo_grupo_1, topo_grupo_2 = st.columns([5, 1])

                with topo_grupo_1:
                    st.markdown(
                        f"### 👥 {grupo_selecionado}"
                    )

                with topo_grupo_2:
                    if st.button(
                        "Fechar",
                        key="fechar_grupo_turma_selecionado",
                        use_container_width=True
                    ):
                        st.session_state["grupo_turma_selecionado"] = ""
                        st.rerun()

                colunas_turmas = st.columns(2)

                for indice_turma, turma in enumerate(grupos_turmas[grupo_selecionado]):
                    turma_id = turma[0]
                    horario = turma[2] or "Sem horário"
                    instrutor = turma[3] or "Não informado"
                    limite = int(turma[4] or 4)
                    total_alunos = int(turma[5] or 0)
                    vagas = max(limite - total_alunos, 0)

                    if vagas == 0:
                        status_vaga = "🔴 Lotada"
                    elif vagas == 1:
                        status_vaga = "🟡 1 vaga"
                    else:
                        status_vaga = f"🟢 {vagas} vagas"

                    with colunas_turmas[indice_turma % 2]:
                        with st.container(border=True):
                            st.markdown(f"#### 🕐 {horario}")
                            st.caption(f"🎓 Instrutor: {instrutor}")

                            info_1, info_2 = st.columns(2)
                            info_1.metric("Alunos", total_alunos)
                            info_2.metric("Vagas", vagas)
                            st.caption(status_vaga)

                            cursor.execute("""
                                SELECT
                                    id,
                                    nome,
                                    telefone,
                                    tabela_preco
                                FROM alunos
                                WHERE turma_id = ?
                                ORDER BY nome
                            """, (
                                turma_id,
                            ))

                            alunos_da_turma = cursor.fetchall()

                            st.markdown("**Alunos matriculados**")

                            if len(alunos_da_turma) == 0:
                                st.caption(
                                    "Nenhum aluno cadastrado nesta turma."
                                )
                            else:
                                for numero, aluno in enumerate(alunos_da_turma, start=1):
                                    nome_aluno = aluno[1]
                                    telefone_aluno = aluno[2] or "Não informado"
                                    tabela_aluno = aluno[3] or "Não informada"

                                    if st.button(
                                        f"👤 {numero}. {nome_aluno}",
                                        key=f"historico_turma_aluno_{aluno[0]}_{turma_id}",
                                        use_container_width=True
                                    ):
                                        abrir_historico_aluno(aluno[0])

                                    st.caption(
                                        f"📱 {telefone_aluno}  •  💳 Tabela: {tabela_aluno}"
                                    )
            else:
                st.info(
                    "Clique em um dos quadros acima para visualizar as turmas daquele grupo de dias."
                )

elif menu == "✅ Presenças":
    st.title("Presenças")

    # =========================
    # QUADROS-RESUMO DE PRESENÇAS
    # =========================
    hoje_quadro_presenca = datetime.now(ZoneInfo("America/Bahia")).date()

    nomes_dias_quadro = {
        0: "Segunda",
        1: "Terça",
        2: "Quarta",
        3: "Quinta",
        4: "Sexta",
        5: "Sábado",
        6: "Domingo"
    }

    dia_quadro_presenca = nomes_dias_quadro[
        hoje_quadro_presenca.weekday()
    ]

    cursor.execute("""
        SELECT
            t.id,
            (
                SELECT COUNT(*)
                FROM alunos a
                WHERE a.turma_id = t.id
                AND NOT EXISTS (
                    SELECT 1
                    FROM trancamentos_matricula tm
                    WHERE tm.aluno_id = a.id
                    AND tm.status = 'Ativo'
                    AND ? BETWEEN
                        tm.data_inicio
                        AND COALESCE(
                            tm.data_fim_prevista,
                            DATE '9999-12-31'
                        )
                )
            ) AS total_fixos,
            (
                SELECT COUNT(*)
                FROM reposicoes r
                WHERE r.turma_reposicao_id = t.id
                AND r.data_reposicao = ?
                AND r.status = 'Agendada'
            ) AS total_reposicoes,
            (
                SELECT COUNT(DISTINCT p.aluno_id)
                FROM presencas p
                WHERE p.turma_id = t.id
                AND p.data = ?
            ) AS total_registrado
        FROM turmas t
        WHERE t.dias LIKE ?
    """, (
        str(hoje_quadro_presenca),
        str(hoje_quadro_presenca),
        str(hoje_quadro_presenca),
        f"%{dia_quadro_presenca}%"
    ))

    turmas_hoje_quadro = cursor.fetchall()
    if hoje_quadro_presenca in calendario_sem_aula():
        turmas_hoje_quadro = []
        st.info("Hoje é um dia sem aula. Não haverá chamadas pendentes.")

    total_turmas_hoje_quadro = 0
    total_chamadas_finalizadas_quadro = 0

    conclusoes_quadro = finalizacoes_periodo(hoje_quadro_presenca, hoje_quadro_presenca)
    for turma_quadro in turmas_hoje_quadro:
        esperado_quadro = (
            (turma_quadro[1] or 0)
            + (turma_quadro[2] or 0)
        )

        concluida_quadro = conclusoes_quadro.get((turma_quadro[0], str(hoje_quadro_presenca)), (False,))[0]
        if esperado_quadro <= 0 and not concluida_quadro and not turma_quadro[3]:
            continue

        total_turmas_hoje_quadro += 1

        if concluida_quadro:
            total_chamadas_finalizadas_quadro += 1

    chamadas_pendentes_hoje_quadro = max(
        total_turmas_hoje_quadro
        - total_chamadas_finalizadas_quadro,
        0
    )

    cursor.execute("""
        SELECT COUNT(*)
        FROM reposicoes
        WHERE status = 'Pendente'
        AND direito_reposicao = 'Sim'
    """)
    reposicoes_pendentes_quadro = (
        cursor.fetchone()[0] or 0
    )

    with st.container(key="resumo_presencas_mobile"):
        col_pres_1, col_pres_2, col_pres_3 = st.columns(3)

        col_pres_1.metric(
            "📋 Turmas de hoje",
            total_turmas_hoje_quadro
        )

        col_pres_2.metric(
            "✅ Chamadas finalizadas",
            total_chamadas_finalizadas_quadro
        )

        col_pres_3.metric(
            "🔄 Reposições pendentes",
            reposicoes_pendentes_quadro
        )

    if chamadas_pendentes_hoje_quadro > 0:
        st.caption(
            f"⚠️ {chamadas_pendentes_hoje_quadro} "
            f"chamada(s) de hoje ainda pendente(s)."
        )

    st.divider()

    with st.container(key="seletor_presencas_mobile"):
        secao_presencas = st.radio(
            "Visualização",
            [
                "✅ Fazer chamada",
                "📋 Histórico de presenças",
                "🔄 Reposições",
                "📅 Ausência futura",
                "🔎 Mapa de vagas",
                "⏩ Adiantar aula"
            ],
            horizontal=True,
            key="secao_presencas"
        )
    # =========================
    # ABA 1 - FAZER CHAMADA
    # =========================
    if secao_presencas == "✅ Fazer chamada":
        st.subheader("Chamadas do dia")

        if "mensagem_chamada" in st.session_state:
            st.success(
                st.session_state["mensagem_chamada"]
            )
            del st.session_state["mensagem_chamada"]

        # =========================
        # DATA DA AULA
        # =========================
        data_aula = st.date_input(
            "Data da aula",
            value=hoje_quadro_presenca,
            key="presenca_data"
        )
        if data_aula in calendario_sem_aula():
            st.info("Data cadastrada como dia sem aula. Nenhuma chamada deve ser lançada.")
            st.stop()

        dia_semana_numero = data_aula.weekday()

        mapa_dias = {
            0: "Segunda",
            1: "Terça",
            2: "Quarta",
            3: "Quinta",
            4: "Sexta",
            5: "Sábado",
            6: "Domingo"
        }

        dia_semana_nome = mapa_dias[
            dia_semana_numero
        ]

        # =========================
        # TURMAS DO DIA
        # =========================
        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                t.instrutor,

                (
                    SELECT COUNT(*)
                    FROM alunos a
                    WHERE a.turma_id = t.id
                    AND NOT EXISTS (
                        SELECT 1
                        FROM trancamentos_matricula tm
                        WHERE tm.aluno_id = a.id
                        AND tm.status = 'Ativo'
                        AND ? BETWEEN
                            tm.data_inicio
                            AND COALESCE(
                                tm.data_fim_prevista,
                                DATE '9999-12-31'
                            )
                    )
                    AND NOT EXISTS (SELECT 1 FROM antecipacoes_aulas aa WHERE aa.aluno_id=a.id AND aa.turma_original_id=t.id AND aa.data_original=? AND aa.status IN ('Agendada','Realizada'))
                ) AS total_fixos,

                (
                    SELECT COUNT(*)
                    FROM reposicoes r
                    WHERE r.turma_reposicao_id = t.id
                    AND r.data_reposicao = ?
                    AND r.status = 'Agendada'
                ) AS total_reposicoes,

                (
                    SELECT COUNT(*)
                    FROM antecipacoes_aulas aa
                    WHERE aa.turma_antecipada_id = t.id
                    AND aa.data_antecipada = ?
                    AND aa.status = 'Agendada'
                ) AS total_antecipacoes,

                (
                    SELECT COUNT(DISTINCT p.aluno_id)
                    FROM presencas p
                    WHERE p.turma_id = t.id
                    AND p.data = ?
                ) AS total_registrado

            FROM turmas t
            WHERE t.dias LIKE ?
            ORDER BY t.horario
        """, (
            str(data_aula),
            str(data_aula),
            str(data_aula),
            str(data_aula),
            str(data_aula),
            f"%{dia_semana_nome}%"
        ))

        turmas_presenca = cursor.fetchall()

        if len(turmas_presenca) == 0:
            st.info(
                f"Nenhuma turma cadastrada para {dia_semana_nome}."
            )

        else:
            # =========================
            # DESCOBRE QUAIS CHAMADAS
            # JÁ FORAM FINALIZADAS
            # =========================
            turmas_pendentes = []
            turmas_finalizadas = []

            conclusoes_dia = finalizacoes_periodo(data_aula, data_aula)
            for turma in turmas_presenca:
                turma_id = turma[0]

                total_fixos = (
                    turma[4]
                    or 0
                )

                total_reposicoes_agendadas = (
                    turma[5]
                    or 0
                )

                total_antecipacoes_agendadas = (
                    turma[6]
                    or 0
                )

                total_registrado = (
                    turma[7]
                    or 0
                )

                total_esperado = (
                    total_fixos
                    + total_reposicoes_agendadas
                    + total_antecipacoes_agendadas
                )

                chamada_finalizada = conclusoes_dia.get((turma_id, str(data_aula)), (False,))[0]
                if not chamada_finalizada and total_esperado == 0 and total_registrado == 0:
                    continue

                if chamada_finalizada:
                    turmas_finalizadas.append(turma)
                else:
                    turmas_pendentes.append(turma)

            lembrar_boletim_chamada(data_aula, turmas_presenca, turmas_finalizadas)

            # Se a turma aberta já foi finalizada,
            # fecha automaticamente o formulário.
            turma_aberta = st.session_state.get(
                "turma_chamada_aberta"
            )

            ids_pendentes = [
                turma[0]
                for turma in turmas_pendentes
            ]

            if turma_aberta not in ids_pendentes:
                st.session_state[
                    "turma_chamada_aberta"
                ] = None

            # =========================
            # CHAMADAS PENDENTES
            # =========================
            st.markdown(
                f"### 🔴 Chamadas pendentes "
                f"({len(turmas_pendentes)})"
            )

            if len(turmas_pendentes) == 0:
                st.success(
                    "✅ Todas as chamadas deste dia foram finalizadas."
                )
            else:
                colunas_chamadas = st.columns(3)

                for indice, turma in enumerate(
                    turmas_pendentes
                ):
                    turma_id = turma[0]
                    dias_turma = turma[1]
                    horario_turma = turma[2]
                    instrutor_turma = (
                        turma[3]
                        or "Não informado"
                    )

                    coluna = colunas_chamadas[
                        indice % 3
                    ]

                    with coluna:
                        with st.container(border=True):
                            st.markdown(
                                f"### 🕐 {horario_turma}"
                            )
                            st.caption(dias_turma)
                            st.caption(
                                f"👨‍🏫 {instrutor_turma}"
                            )
                            st.caption(
                                "🟠 Registros salvos — conferir e finalizar" if turma[7] else "🔴 Não iniciada"
                            )

                            if turma[7]:
                                confirmar_chamada_historica(turma_id, data_aula, "presencas")

                            if st.button(
                                "Fazer chamada",
                                key=(
                                    f"abrir_chamada_"
                                    f"{turma_id}_"
                                    f"{data_aula}"
                                ),
                                use_container_width=True
                            ):
                                st.session_state[
                                    "turma_chamada_aberta"
                                ] = turma_id
                                st.rerun()

            # =========================
            # CHAMADAS FINALIZADAS
            # =========================
            if (
                "turma_finalizada_detalhes"
                not in st.session_state
            ):
                st.session_state[
                    "turma_finalizada_detalhes"
                ] = None

            if len(turmas_finalizadas) > 0:
                with st.expander(
                    f"✅ Chamadas finalizadas "
                    f"({len(turmas_finalizadas)})",
                    expanded=False
                ):
                    for turma in turmas_finalizadas:
                        turma_id_finalizada = turma[0]
                        dias_finalizada = turma[1]
                        horario_finalizada = turma[2]

                        with st.container(border=True):
                            st.markdown(
                                f"**🕐 {horario_finalizada}**"
                            )

                            st.caption(
                                dias_finalizada
                            )

                            col_ver, col_excluir = st.columns(2)

                            with col_ver:
                                if st.button(
                                    "👁️ Ver informações",
                                    key=(
                                        f"ver_chamada_finalizada_"
                                        f"{turma_id_finalizada}_"
                                        f"{data_aula}"
                                    ),
                                    use_container_width=True
                                ):
                                    chave_detalhes = (
                                        turma_id_finalizada,
                                        str(data_aula)
                                    )

                                    if (
                                        st.session_state[
                                            "turma_finalizada_detalhes"
                                        ]
                                        == chave_detalhes
                                    ):
                                        st.session_state[
                                            "turma_finalizada_detalhes"
                                        ] = None
                                    else:
                                        st.session_state[
                                            "turma_finalizada_detalhes"
                                        ] = chave_detalhes

                            chave_exclusao = (
                                f"confirmar_excluir_chamada_"
                                f"{turma_id_finalizada}_"
                                f"{data_aula}"
                            )

                            meta = conclusoes_dia.get((turma_id_finalizada, str(data_aula)))
                            if meta and meta[2]:
                                st.caption(f"Finalizada por {meta[1]} em {meta[2].astimezone(ZoneInfo('America/Bahia')):%d/%m/%Y %H:%M}")
                            if meta and not meta[2]:
                                st.caption("Chamada antiga reconhecida pelos registros salvos; confira se necessário.")
                            with col_excluir:
                                if st.button("Reabrir chamada", key=f"reabrir_{turma_id_finalizada}_{data_aula}", use_container_width=True):
                                    registrar_finalizacao(turma_id_finalizada, data_aula, False)
                                    st.session_state["turma_chamada_aberta"] = turma_id_finalizada
                                    st.rerun()
                                if st.button(
                                    "🗑️ Excluir chamada",
                                    key=(
                                        f"excluir_chamada_finalizada_"
                                        f"{turma_id_finalizada}_"
                                        f"{data_aula}"
                                    ),
                                    use_container_width=True
                                ):
                                    st.session_state[
                                        chave_exclusao
                                    ] = True

                            if st.session_state.get(
                                chave_exclusao,
                                False
                            ):
                                st.warning(
                                    "⚠️ Isso excluirá toda a chamada "
                                    "desta turma nesta data."
                                )

                                col_confirmar, col_cancelar = (
                                    st.columns(2)
                                )

                                with col_confirmar:
                                    if st.button(
                                        "✅ Confirmar exclusão",
                                        key=(
                                            f"confirmar_exclusao_chamada_"
                                            f"{turma_id_finalizada}_"
                                            f"{data_aula}"
                                        ),
                                        use_container_width=True
                                    ):
                                        # Remove reposições ainda não
                                        # realizadas que nasceram de
                                        # faltas justificadas desta chamada.
                                        cursor.execute("""
                                            DELETE FROM reposicoes
                                            WHERE data_falta = ?
                                            AND status IN (
                                                'Pendente',
                                                'Agendada'
                                            )
                                            AND aluno_id IN (
                                                SELECT aluno_id
                                                FROM presencas
                                                WHERE turma_id = ?
                                                AND data = ?
                                                AND status =
                                                    'Ausência justificada'
                                            )
                                        """, (
                                            str(data_aula),
                                            turma_id_finalizada,
                                            str(data_aula)
                                        ))

                                        # Exclui todos os registros da
                                        # chamada desta turma/data.
                                        cursor.execute("""
                                            DELETE FROM presencas
                                            WHERE turma_id = ?
                                            AND data = ?
                                        """, (
                                            turma_id_finalizada,
                                            str(data_aula)
                                        ))

                                        registrar_finalizacao(turma_id_finalizada, data_aula, False)
                                        conn.commit()

                                        st.session_state.pop(
                                            chave_exclusao,
                                            None
                                        )

                                        st.session_state[
                                            "turma_finalizada_detalhes"
                                        ] = None

                                        st.success(
                                            "✅ Chamada excluída "
                                            "com sucesso."
                                        )

                                        st.rerun()

                                with col_cancelar:
                                    if st.button(
                                        "Cancelar",
                                        key=(
                                            f"cancelar_exclusao_chamada_"
                                            f"{turma_id_finalizada}_"
                                            f"{data_aula}"
                                        ),
                                        use_container_width=True
                                    ):
                                        st.session_state.pop(
                                            chave_exclusao,
                                            None
                                        )
                                        st.rerun()

                            chave_atual = (
                                turma_id_finalizada,
                                str(data_aula)
                            )

                            if (
                                st.session_state[
                                    "turma_finalizada_detalhes"
                                ]
                                == chave_atual
                            ):
                                cursor.execute("""
                                    SELECT
                                        a.nome,
                                        p.status,
                                        p.instrutor_aula
                                    FROM presencas p
                                    INNER JOIN alunos a
                                        ON p.aluno_id = a.id
                                    WHERE p.turma_id = ?
                                    AND p.data = ?
                                    ORDER BY a.nome
                                """, (
                                    turma_id_finalizada,
                                    str(data_aula)
                                ))

                                detalhes_chamada = (
                                    cursor.fetchall()
                                )

                                if len(detalhes_chamada) == 0:
                                    st.caption(
                                        "Nenhuma informação "
                                        "encontrada."
                                    )

                                else:
                                    instrutores_chamada = []

                                    for detalhe in detalhes_chamada:
                                        instrutor_registro = (
                                            detalhe[3]
                                            or "Não informado"
                                        )

                                        if (
                                            instrutor_registro
                                            not in instrutores_chamada
                                        ):
                                            instrutores_chamada.append(
                                                instrutor_registro
                                            )

                                    st.caption(
                                        "👨‍🏫 Instrutor: "
                                        + ", ".join(
                                            instrutores_chamada
                                        )
                                    )

                                    st.markdown(
                                        "**Alunos:**"
                                    )

                                    for detalhe in detalhes_chamada:
                                        aluno_id_detalhe = detalhe[0]
                                        nome_aluno = detalhe[1]
                                        status_aluno = detalhe[2]

                                        col_nome_det, col_status_det = (
                                            st.columns([2, 1])
                                        )

                                        if col_nome_det.button(
                                            f"👤 {nome_aluno}",
                                            key=(
                                                f"historico_chamada_"
                                                f"{aluno_id_detalhe}_"
                                                f"{turma_id_finalizada}_"
                                                f"{data_aula}"
                                            ),
                                            use_container_width=True
                                        ):
                                            abrir_historico_aluno(
                                                aluno_id_detalhe
                                            )

                                        col_status_det.write(
                                            status_aluno
                                        )

            turma_id_presenca = st.session_state.get(
                "turma_chamada_aberta"
            )

            # =========================
            # FORMULÁRIO DA CHAMADA
            # =========================
            if turma_id_presenca in ids_pendentes:
                turma_selecionada = None

                for turma in turmas_presenca:
                    if turma[0] == turma_id_presenca:
                        turma_selecionada = turma
                        break

                if turma_selecionada:
                    st.divider()

                    st.markdown(
                        f"## 🕐 {turma_selecionada[2]}"
                    )
                    st.caption(
                        turma_selecionada[1]
                    )

                    instrutor_padrao = (
                        turma_selecionada[3]
                    )

                    # =========================
                    # INSTRUTOR DESTA AULA
                    # =========================
                    cursor.execute("""
                        SELECT nome
                        FROM instrutores
                        ORDER BY nome
                    """)

                    instrutores_cadastrados = (
                        cursor.fetchall()
                    )

                    nomes_instrutores = [
                        instrutor[0]
                        for instrutor in instrutores_cadastrados
                    ]

                    if len(nomes_instrutores) == 0:
                        st.warning(
                            "Nenhum instrutor cadastrado."
                        )
                        instrutor_aula = instrutor_padrao
                    else:
                        if instrutor_padrao in nomes_instrutores:
                            indice_instrutor = (
                                nomes_instrutores.index(
                                    instrutor_padrao
                                )
                            )
                        else:
                            indice_instrutor = 0

                        instrutor_aula = st.selectbox(
                            "👨‍🏫 Instrutor desta aula",
                            nomes_instrutores,
                            index=indice_instrutor,
                            key=(
                                f"instrutor_aula_"
                                f"{turma_id_presenca}_"
                                f"{data_aula}"
                            )
                        )

                    cursor.execute("""SELECT af.id, af.aluno_id, a.nome FROM ausencias_futuras af LEFT JOIN alunos a ON a.id=af.aluno_id WHERE af.turma_id=? AND af.data=? ORDER BY a.nome""", (turma_id_presenca, str(data_aula)))
                    ausencias_chamada = cursor.fetchall()
                    if ausencias_chamada:
                        st.markdown("### 📅 Ausências programadas")
                        for af_id, af_aluno, af_nome in ausencias_chamada:
                            st.write(af_nome or f"Aluno #{af_aluno}")
                            mostrar_cancelamento_ausencia(af_id, af_aluno, turma_id_presenca, data_aula, "chamada")

                    cursor.execute("""SELECT aa.id, aa.aluno_id, a.nome, aa.turma_antecipada_id, aa.data_antecipada
                        FROM antecipacoes_aulas aa LEFT JOIN alunos a ON a.id=aa.aluno_id
                        WHERE aa.turma_original_id=? AND aa.data_original=? AND aa.status IN ('Agendada','Realizada')""", (turma_id_presenca, str(data_aula)))
                    antecipacoes_originais = cursor.fetchall()
                    if antecipacoes_originais:
                        st.markdown("### Aulas antecipadas desta turma")
                        for ant_id, ant_aluno, ant_nome, ant_destino, ant_dia in antecipacoes_originais:
                            st.write(f"{ant_nome or ant_aluno} — {ant_dia:%d/%m/%Y}")
                            mostrar_cancelamento_antecipacao(ant_id, ant_aluno, turma_id_presenca, data_aula, ant_destino, ant_dia, "chamada")

                    # =========================
                    # ALUNOS FIXOS
                    # =========================
                    cursor.execute("""
                        SELECT a.id, a.nome
                        FROM alunos a
                        WHERE a.turma_id = ?
                        AND NOT EXISTS (
                            SELECT 1
                            FROM trancamentos_matricula tm
                            WHERE tm.aluno_id = a.id
                            AND tm.status = 'Ativo'
                            AND ? BETWEEN
                                tm.data_inicio
                                AND COALESCE(
                                    tm.data_fim_prevista,
                                    DATE '9999-12-31'
                                )
                        )
                        AND NOT EXISTS (
                            SELECT 1
                            FROM antecipacoes_aulas aa
                            WHERE aa.aluno_id = a.id
                            AND aa.turma_original_id = a.turma_id
                            AND aa.data_original = ?
                            AND aa.status IN ('Agendada', 'Realizada')
                        )
                        ORDER BY a.nome
                    """, (
                        turma_id_presenca,
                        str(data_aula),
                        str(data_aula)
                    ))

                    alunos_turma = cursor.fetchall()

                    # =========================
                    # REPOSIÇÕES AGENDADAS
                    # =========================
                    cursor.execute("""
                        SELECT
                            a.id,
                            a.nome,
                            r.id
                        FROM reposicoes r
                        INNER JOIN alunos a
                            ON r.aluno_id = a.id
                        WHERE r.turma_reposicao_id = ?
                        AND r.data_reposicao = ?
                        AND r.status = 'Agendada'
                        ORDER BY a.nome
                    """, (
                        turma_id_presenca,
                        str(data_aula)
                    ))

                    alunos_reposicao = (
                        cursor.fetchall()
                    )

                    # =========================
                    # AULAS ANTECIPADAS AGENDADAS
                    # =========================
                    cursor.execute("""
                        SELECT
                            a.id,
                            a.nome,
                            aa.id
                        FROM antecipacoes_aulas aa
                        INNER JOIN alunos a
                            ON a.id = aa.aluno_id
                        WHERE aa.turma_antecipada_id = ?
                        AND aa.data_antecipada = ?
                        AND aa.status = 'Agendada'
                        ORDER BY a.nome
                    """, (
                        turma_id_presenca,
                        str(data_aula)
                    ))

                    alunos_antecipacao_chamada = (
                        cursor.fetchall()
                    )

                    cursor.execute("SELECT aluno_id, status, instrutor_aula FROM presencas WHERE turma_id=? AND data=?", (turma_id_presenca, str(data_aula)))
                    registros_salvos = {r[0]: (r[1], r[2]) for r in cursor.fetchall()}
                    ids_editaveis = {r[0] for r in alunos_turma + alunos_reposicao + alunos_antecipacao_chamada}
                    outros_registros = {k:v for k,v in registros_salvos.items() if k not in ids_editaveis}
                    if registros_salvos:
                        st.info("Há registros já salvos. Confira antes de finalizar; registros de alunos fora da lista atual serão preservados.")
                        for aid, (sit, _) in outros_registros.items():
                            cursor.execute("SELECT nome FROM alunos WHERE id=?", (aid,))
                            nome_reg = cursor.fetchone()
                            st.write(f"{nome_reg[0] if nome_reg else aid} — {sit} (já salvo)")
                    def indice_salvo(aid, opcoes):
                        situacao = registros_salvos.get(aid, (None, None))[0]
                        return opcoes.index(situacao) if situacao in opcoes else None
                    if (
                        len(alunos_turma) == 0
                        and len(alunos_reposicao) == 0
                        and len(alunos_antecipacao_chamada) == 0
                        and not registros_salvos
                    ):
                        st.warning(
                            "Não há alunos cadastrados "
                            "ou reposições agendadas "
                            "nessa turma."
                        )
                    else:
                        st.subheader("Alunos")

                        presencas_marcadas = []

                        # =========================
                        # ALUNOS DA TURMA
                        # =========================
                        for aluno in alunos_turma:
                            aluno_id = aluno[0]
                            aluno_nome = aluno[1]

                            if st.button(
                                f"👤 {aluno_nome}",
                                key=(
                                    f"historico_chamada_aberta_"
                                    f"{aluno_id}_"
                                    f"{turma_id_presenca}"
                                ),
                                use_container_width=True
                            ):
                                abrir_historico_aluno(
                                    aluno_id
                                )

                            status = st.radio(
                                "Status",
                                [
                                    "Presente",
                                    "Falta",
                                    "Ausência justificada"
                                ],
                                index=indice_salvo(aluno_id, ['Presente', 'Falta', 'Ausência justificada']),
                                horizontal=True,
                                key=(
                                    f"presenca_"
                                    f"{turma_id_presenca}_"
                                    f"{aluno_id}_"
                                    f"{data_aula}"
                                )
                            )

                            motivo_ausencia = ""

                            if status == "Ausência justificada":
                                motivo_ausencia = st.text_input(
                                    "Motivo da ausência",
                                    placeholder=(
                                        "Ex.: consulta médica, "
                                        "mal-estar, viagem..."
                                    ),
                                    key=(
                                        f"motivo_ausencia_"
                                        f"{turma_id_presenca}_"
                                        f"{aluno_id}_"
                                        f"{data_aula}"
                                    )
                                )

                            presencas_marcadas.append(
                                (
                                    aluno_id,
                                    turma_id_presenca,
                                    str(data_aula),
                                    status,
                                    None,
                                    motivo_ausencia
                                )
                            )

                        # =========================
                        # ALUNOS DE REPOSIÇÃO
                        # =========================
                        if len(alunos_reposicao) > 0:
                            st.markdown(
                                "### 🔄 Reposições agendadas"
                            )

                            for reposicao in alunos_reposicao:
                                aluno_id = reposicao[0]
                                aluno_nome = reposicao[1]
                                reposicao_id = reposicao[2]

                                if st.button(
                                    f"👤 {aluno_nome}",
                                    key=(
                                        f"historico_reposicao_chamada_"
                                        f"{aluno_id}_{reposicao_id}"
                                    ),
                                    use_container_width=True
                                ):
                                    abrir_historico_aluno(
                                        aluno_id
                                    )

                                status = st.radio(
                                    "Status da reposição",
                                    [
                                        "Reposição",
                                        "Não compareceu"
                                    ],
                                    index=indice_salvo(aluno_id, ['Reposição', 'Não compareceu']),
                                horizontal=True,
                                    key=(
                                        f"reposicao_chamada_"
                                        f"{reposicao_id}_"
                                        f"{data_aula}"
                                    )
                                )

                                presencas_marcadas.append(
                                    (
                                        aluno_id,
                                        turma_id_presenca,
                                        str(data_aula),
                                        status,
                                        reposicao_id
                                    )
                                )

                        # =========================
                        # ALUNOS DE AULA ANTECIPADA
                        # =========================
                        if len(alunos_antecipacao_chamada) > 0:
                            st.markdown(
                                "### ⏩ Aulas antecipadas"
                            )

                            for antecipacao in (
                                alunos_antecipacao_chamada
                            ):
                                aluno_id = antecipacao[0]
                                aluno_nome = antecipacao[1]
                                antecipacao_id = antecipacao[2]

                                if st.button(
                                    f"👤 {aluno_nome}",
                                    key=(
                                        f"historico_antecipacao_chamada_"
                                        f"{aluno_id}_{antecipacao_id}"
                                    ),
                                    use_container_width=True
                                ):
                                    abrir_historico_aluno(
                                        aluno_id
                                    )

                                status = st.radio(
                                    "Status da antecipação",
                                    [
                                        "Antecipação",
                                        "Não compareceu"
                                    ],
                                    index=indice_salvo(aluno_id, ['Antecipação', 'Não compareceu']),
                                horizontal=True,
                                    key=(
                                        f"antecipacao_chamada_"
                                        f"{antecipacao_id}_"
                                        f"{data_aula}"
                                    )
                                )

                                presencas_marcadas.append(
                                    (
                                        aluno_id,
                                        turma_id_presenca,
                                        str(data_aula),
                                        status,
                                        None,
                                        "",
                                        antecipacao_id
                                    )
                                )

                        # =========================
                        # SALVAR CHAMADA
                        # =========================
                        if st.button(
                            "✅ Salvar e finalizar chamada",
                            key=(
                                f"salvar_chamada_"
                                f"{turma_id_presenca}_"
                                f"{data_aula}"
                            ),
                            use_container_width=True
                        ):
                            if any(item[3] is None for item in presencas_marcadas):
                                st.error("Selecione a situação de todos os alunos antes de finalizar.")
                                st.stop()
                            for item in presencas_marcadas:
                                if item[3] == "Presente":
                                    cursor.execute("""SELECT 1 FROM ausencias_futuras af WHERE af.aluno_id=? AND af.turma_id=? AND af.data=?""", (item[0], item[1], item[2]))
                                    if cursor.fetchone():
                                        st.error("Cancele primeiro a ausência programada do aluno presente, na seção acima.")
                                        st.stop()
                            for presenca in presencas_marcadas:
                                aluno_id = presenca[0]
                                turma_id = presenca[1]
                                data = presenca[2]
                                status = presenca[3]

                                reposicao_id = None
                                motivo_ausencia = ""
                                antecipacao_id = None

                                if len(presenca) > 4:
                                    reposicao_id = presenca[4]

                                if len(presenca) > 5:
                                    motivo_ausencia = (
                                        presenca[5]
                                        or ""
                                    )

                                if len(presenca) > 6:
                                    antecipacao_id = presenca[6]

                                cursor.execute("""
                                    SELECT id
                                    FROM presencas
                                    WHERE aluno_id = ?
                                    AND turma_id = ?
                                    AND data = ?
                                """, (
                                    aluno_id,
                                    turma_id,
                                    data
                                ))

                                presenca_existente = (
                                    cursor.fetchone()
                                )

                                if presenca_existente and registros_salvos.get(aluno_id, (None, None))[0] == status:
                                    continue
                                if presenca_existente:
                                    cursor.execute("""
                                        UPDATE presencas
                                        SET
                                            status = ?,
                                            instrutor_aula = ?
                                        WHERE id = ?
                                    """, (
                                        status,
                                        instrutor_aula,
                                        presenca_existente[0]
                                    ))
                                else:
                                    cursor.execute("""
                                        INSERT INTO presencas
                                        (
                                            aluno_id,
                                            turma_id,
                                            data,
                                            status,
                                            instrutor_aula
                                        )
                                        VALUES (?, ?, ?, ?, ?)
                                    """, (
                                        aluno_id,
                                        turma_id,
                                        data,
                                        status,
                                        instrutor_aula
                                    ))

                                # =========================
                                # AUSÊNCIA JUSTIFICADA
                                # GARANTE REPOSIÇÃO PENDENTE
                                # =========================
                                if status == "Ausência justificada":
                                    cursor.execute("""
                                        SELECT
                                            id,
                                            status
                                        FROM reposicoes
                                        WHERE aluno_id = ?
                                        AND data_falta = ?
                                        ORDER BY id DESC
                                        LIMIT 1
                                    """, (
                                        aluno_id,
                                        data
                                    ))

                                    reposicao_ausencia = (
                                        cursor.fetchone()
                                    )

                                    # Não existe reposição para essa falta:
                                    # cria automaticamente como Pendente.
                                    if reposicao_ausencia is None:
                                        cursor.execute("""
                                            INSERT INTO reposicoes
                                            (
                                                aluno_id,
                                                data_falta,
                                                motivo,
                                                direito_reposicao,
                                                data_reposicao,
                                                status,
                                                turma_reposicao_id,
                                                observacao
                                            )
                                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                        """, (
                                            aluno_id,
                                            data,
                                            motivo_ausencia,
                                            "Sim",
                                            None,
                                            "Pendente",
                                            None,
                                            "Gerada automaticamente pela chamada"
                                        ))

                                    # Já existe, mas ainda não foi realizada:
                                    # garante que volte para a fila de agendamento.
                                    elif reposicao_ausencia[1] == "Pendente":
                                        cursor.execute("""
                                            UPDATE reposicoes
                                            SET
                                                motivo = ?,
                                                direito_reposicao = 'Sim',
                                                data_reposicao = NULL,
                                                turma_reposicao_id = NULL,
                                                status = 'Pendente',
                                                observacao =
                                                    'Gerada automaticamente pela chamada'
                                            WHERE id = ?
                                        """, (
                                            motivo_ausencia,
                                            reposicao_ausencia[0]
                                        ))

                                elif status in (
                                    "Presente",
                                    "Falta"
                                ):
                                    cursor.execute("""
                                        DELETE FROM reposicoes
                                        WHERE aluno_id = ?
                                        AND data_falta = ?
                                        AND status IN (
                                            'Pendente',
                                            'Agendada'
                                        )
                                    """, (
                                        aluno_id,
                                        data
                                    ))

                                # =========================
                                # REPOSIÇÃO REALIZADA
                                # =========================
                                if (
                                    reposicao_id is not None
                                    and status == "Reposição"
                                ):
                                    cursor.execute("""
                                        UPDATE reposicoes
                                        SET status = 'Realizada'
                                        WHERE id = ?
                                    """, (
                                        reposicao_id,
                                    ))


                                # =========================
                                # ANTECIPAÇÃO REALIZADA
                                # =========================
                                if antecipacao_id is not None:
                                    if status == "Antecipação":
                                        cursor.execute("""
                                            UPDATE antecipacoes_aulas
                                            SET status = 'Realizada'
                                            WHERE id = ?
                                        """, (
                                            antecipacao_id,
                                        ))
                                    elif status == "Não compareceu":
                                        cursor.execute("""
                                            UPDATE antecipacoes_aulas
                                            SET status = 'Cancelada'
                                            WHERE id = ?
                                        """, (
                                            antecipacao_id,
                                        ))

                            # =========================
                            # CONFERÊNCIA FINAL
                            # GARANTE QUE TODA AUSÊNCIA
                            # JUSTIFICADA TENHA REPOSIÇÃO
                            # =========================
                            cursor.execute("""
                                UPDATE reposicoes r
                                SET
                                    direito_reposicao = 'Sim',
                                    data_reposicao = NULL,
                                    turma_reposicao_id = NULL,
                                    status = 'Pendente',
                                    observacao =
                                        'Gerada automaticamente pela chamada'
                                FROM presencas p
                                WHERE r.aluno_id = p.aluno_id
                                AND r.data_falta = p.data
                                AND p.turma_id = ?
                                AND p.data = ?
                                AND p.status = 'Ausência justificada'
                                AND r.status = 'Pendente'
                            """, (
                                turma_id_presenca,
                                str(data_aula)
                            ))

                            cursor.execute("""
                                INSERT INTO reposicoes
                                (
                                    aluno_id,
                                    data_falta,
                                    motivo,
                                    direito_reposicao,
                                    data_reposicao,
                                    status,
                                    turma_reposicao_id,
                                    observacao
                                )
                                SELECT
                                    p.aluno_id,
                                    p.data,
                                    'Ausência justificada',
                                    'Sim',
                                    NULL,
                                    'Pendente',
                                    NULL,
                                    'Gerada automaticamente pela chamada'
                                FROM presencas p
                                WHERE p.turma_id = ?
                                AND p.data = ?
                                AND p.status = 'Ausência justificada'
                                AND NOT EXISTS (
                                    SELECT 1
                                    FROM reposicoes r
                                    WHERE r.aluno_id = p.aluno_id
                                    AND r.data_falta = p.data
                                )
                            """, (
                                turma_id_presenca,
                                str(data_aula)
                            ))

                            registrar_finalizacao(turma_id_presenca, data_aula, True)
                            conn.commit()

                            st.session_state[
                                "turma_chamada_aberta"
                            ] = None

                            st.session_state[
                                "mensagem_chamada"
                            ] = (
                                "✅ Chamada finalizada com sucesso!"
                            )

                            st.rerun()

    # =========================
    # ABA 2 - HISTÓRICO
    # =========================
    elif secao_presencas == "📋 Histórico de presenças":
        st.subheader("Histórico de presenças")

        # =========================
        # TURMAS / HORÁRIOS
        # =========================
        cursor.execute("""
            SELECT
                id,
                dias,
                horario
            FROM turmas
            ORDER BY
                horario,
                dias
        """)

        turmas_historico = cursor.fetchall()

        opcoes_turmas_historico = {
            f"{turma[1]} - {turma[2]}": turma[0]
            for turma in turmas_historico
        }

        lista_turmas_historico = (
            ["Todas as turmas"]
            + list(opcoes_turmas_historico.keys())
        )

        # =========================
        # VALORES INICIAIS DOS FILTROS
        # =========================
        if "filtro_turma_aplicado" not in st.session_state:
            st.session_state[
                "filtro_turma_aplicado"
            ] = None

        if "filtro_data_aplicado" not in st.session_state:
            st.session_state[
                "filtro_data_aplicado"
            ] = None

        # =========================
        # CAMPOS DE BUSCA
        # =========================
        turma_historico_selecionada = st.selectbox(
            "Buscar por turma / horário",
            lista_turmas_historico,
            key="historico_presenca_turma"
        )

        filtro_data = st.selectbox(
            "Buscar por data",
            [
                "Todas as datas",
                "Escolher uma data"
            ],
            key="historico_filtro_data"
        )

        if filtro_data == "Escolher uma data":
            data_selecionada = st.date_input(
                "Data",
                key="historico_presenca_data"
            )
        else:
            data_selecionada = None

        # =========================
        # BOTÃO BUSCAR
        # =========================
        if st.button(
            "🔎 Buscar",
            key="buscar_historico_presencas"
        ):

            if (
                turma_historico_selecionada
                == "Todas as turmas"
            ):
                st.session_state[
                    "filtro_turma_aplicado"
                ] = None

            else:
                st.session_state[
                    "filtro_turma_aplicado"
                ] = opcoes_turmas_historico[
                    turma_historico_selecionada
                ]

            st.session_state[
                "filtro_data_aplicado"
            ] = data_selecionada

        turma_id_aplicada = st.session_state[
            "filtro_turma_aplicado"
        ]

        data_aplicada = st.session_state[
            "filtro_data_aplicado"
        ]

        # =========================
        # CONSULTA DO HISTÓRICO
        # =========================

        # TODAS AS TURMAS + TODAS AS DATAS
        if (
            turma_id_aplicada is None
            and data_aplicada is None
        ):
            cursor.execute("""
                SELECT
                    p.id,
                    a.nome,
                    t.dias,
                    t.horario,
                    p.data,
                    p.status
                FROM presencas p
                INNER JOIN alunos a
                    ON p.aluno_id = a.id
                INNER JOIN turmas t
                    ON p.turma_id = t.id
                ORDER BY
                    t.horario,
                    p.data DESC,
                    t.dias,
                    a.nome
            """)

        # TURMA ESPECÍFICA + TODAS AS DATAS
        elif (
            turma_id_aplicada is not None
            and data_aplicada is None
        ):
            cursor.execute("""
                SELECT
                    p.id,
                    a.nome,
                    t.dias,
                    t.horario,
                    p.data,
                    p.status
                FROM presencas p
                INNER JOIN alunos a
                    ON p.aluno_id = a.id
                INNER JOIN turmas t
                    ON p.turma_id = t.id
                WHERE p.turma_id = ?
                ORDER BY
                    p.data DESC,
                    a.nome
            """, (
                turma_id_aplicada,
            ))

        # TODAS AS TURMAS + DATA ESPECÍFICA
        elif (
            turma_id_aplicada is None
            and data_aplicada is not None
        ):
            cursor.execute("""
                SELECT
                    p.id,
                    a.nome,
                    t.dias,
                    t.horario,
                    p.data,
                    p.status
                FROM presencas p
                INNER JOIN alunos a
                    ON p.aluno_id = a.id
                INNER JOIN turmas t
                    ON p.turma_id = t.id
                WHERE p.data = ?
                ORDER BY
                    t.horario,
                    t.dias,
                    a.nome
            """, (
                str(data_aplicada),
            ))

        # TURMA ESPECÍFICA + DATA ESPECÍFICA
        else:
            cursor.execute("""
                SELECT
                    p.id,
                    a.nome,
                    t.dias,
                    t.horario,
                    p.data,
                    p.status
                FROM presencas p
                INNER JOIN alunos a
                    ON p.aluno_id = a.id
                INNER JOIN turmas t
                    ON p.turma_id = t.id
                WHERE p.turma_id = ?
                AND p.data = ?
                ORDER BY
                    a.nome
            """, (
                turma_id_aplicada,
                str(data_aplicada)
            ))

        historico_presencas = cursor.fetchall()

        # =========================
        # RESULTADOS
        # =========================
        if len(historico_presencas) == 0:
            st.info(
                "Nenhuma presença encontrada "
                "com os filtros selecionados."
            )

        else:
            horario_anterior = None
            data_anterior = None

            # Monta todo o histórico em um único bloco visual.
            # Isso evita muitos elementos dinâmicos na página.
            linhas_historico = []

            # Guarda os registros para exclusão em um único seletor.
            opcoes_exclusao = {}

            for registro in historico_presencas:
                presenca_id = registro[0]
                nome_registro = registro[1]
                dias_registro = registro[2]
                horario_registro = (
                    registro[3]
                    or "Horário não informado"
                )

                data_registro = str(registro[4])
                status_registro = registro[5]

                try:
                    data_formatada = (
                        datetime.strptime(
                            data_registro,
                            "%Y-%m-%d"
                        ).strftime("%d/%m/%Y")
                    )
                except Exception:
                    data_formatada = data_registro

                # Quando estiver vendo todas as turmas,
                # cria um título para cada horário.
                if turma_id_aplicada is None:
                    if horario_registro != horario_anterior:
                        if horario_anterior is not None:
                            linhas_historico.append("---")

                        linhas_historico.append(
                            f"🕐 {horario_registro}"
                        )

                        horario_anterior = horario_registro
                        data_anterior = None

                # Cria um título para cada data.
                if data_registro != data_anterior:
                    linhas_historico.append(
                        f"📅 {data_formatada}"
                    )
                    data_anterior = data_registro

                # Limpa espaços e caracteres estranhos
                # antes de mostrar os dados no histórico.
                nome_registro = str(
                    nome_registro or ""
                ).strip()

                dias_registro = str(
                    dias_registro or ""
                ).strip()

                horario_registro = str(
                    horario_registro or ""
                ).strip()

                status_registro = str(
                    status_registro or ""
                ).strip()

                # Linha da presença sem Markdown.
                linhas_historico.append(
                    f"{nome_registro} | "
                    f"{dias_registro} - "
                    f"{horario_registro} | "
                    f"{status_registro}"
                )

                label_exclusao = (
                    f"{data_formatada} | "
                    f"{nome_registro} | "
                    f"{dias_registro} - {horario_registro} | "
                    f"{status_registro} | ID {presenca_id}"
                )

                opcoes_exclusao[label_exclusao] = presenca_id

            # Renderiza o histórico como texto puro.
            # Isso evita conflito de Markdown/HTML com nomes
            # ou outros dados vindos do banco.
            st.text(
                "\n\n".join(linhas_historico)
            )

            st.divider()
            st.markdown("### 🗑️ Excluir registro")

            lista_exclusao = (
                [""]
                + list(opcoes_exclusao.keys())
            )

            registro_excluir = st.selectbox(
                "Selecione a presença que deseja excluir",
                lista_exclusao,
                key="historico_registro_excluir"
            )

            if registro_excluir != "":
                if st.button(
                    "🗑️ Excluir presença selecionada",
                    key="historico_excluir_presenca"
                ):
                    presenca_id_excluir = (
                        opcoes_exclusao[
                            registro_excluir
                        ]
                    )

                    cursor.execute("""
                        SELECT
                            aluno_id,
                            turma_id,
                            data,
                            status
                        FROM presencas
                        WHERE id = ?
                    """, (
                        presenca_id_excluir,
                    ))

                    dados_presenca = cursor.fetchone()

                    if dados_presenca:
                        aluno_id_excluir = dados_presenca[0]
                        turma_id_excluir = dados_presenca[1]
                        data_excluir = dados_presenca[2]
                        status_excluir = dados_presenca[3]

                        # Se era uma reposição realizada,
                        # volta a reposição para Agendada.
                        if status_excluir == "Reposição":
                            cursor.execute("""
                                UPDATE reposicoes
                                SET status = 'Agendada'
                                WHERE aluno_id = ?
                                AND data_reposicao = ?
                                AND turma_reposicao_id = ?
                                AND status = 'Realizada'
                            """, (
                                aluno_id_excluir,
                                data_excluir,
                                turma_id_excluir
                            ))

                        # Se era ausência justificada,
                        # remove a reposição correspondente.
                        if (
                            status_excluir
                            == "Ausência justificada"
                        ):
                            cursor.execute("""
                                DELETE FROM reposicoes
                                WHERE aluno_id = ?
                                AND data_falta = ?
                                AND status IN (
                                    'Pendente',
                                    'Agendada'
                                )
                            """, (
                                aluno_id_excluir,
                                data_excluir
                            ))

                        cursor.execute("""
                            DELETE FROM presencas
                            WHERE id = ?
                        """, (
                            presenca_id_excluir,
                        ))

                        registrar_finalizacao(turma_id_excluir, data_excluir, False)
                        conn.commit()

                        st.session_state[
                            "mensagem_historico"
                        ] = (
                            "✅ Presença excluída com sucesso!"
                        )

                        st.rerun()

    # =========================
    # REPOSIÇÕES
    # =========================
    elif secao_presencas == "🔄 Reposições":
        st.subheader("Reposições")

        st.subheader("Reposições registradas")

        cursor.execute("""
            SELECT
                r.id,
                a.nome,
                r.data_falta,
                r.motivo,
                r.direito_reposicao,
                r.data_reposicao,
                r.status,
                t.dias,
                t.horario,
                r.observacao,
                r.turma_reposicao_id
            FROM reposicoes r
            INNER JOIN alunos a
                ON r.aluno_id = a.id
            LEFT JOIN turmas t
                ON r.turma_reposicao_id = t.id
            ORDER BY r.id DESC
        """)

        reposicoes = cursor.fetchall()

        # Turmas disponíveis para editar agendamentos
        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                COALESCE(t.limite_alunos, 4),
                COUNT(a.id) AS total_fixos
            FROM turmas t
            LEFT JOIN alunos a
                ON a.turma_id = t.id
            GROUP BY
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos
            ORDER BY t.dias, t.horario
        """)

        turmas_edicao_reposicao = cursor.fetchall()

        opcoes_turmas_edicao_reposicao = {
            (
                f"{t[1]} - {t[2]} | "
                f"Instrutor: {t[3]}"
            ): t[0]
            for t in turmas_edicao_reposicao
        }

        if len(reposicoes) == 0:
            st.info(
                "Nenhuma reposição registrada."
            )

        else:
            reposicoes_pendentes = [
                reposicao
                for reposicao in reposicoes
                if reposicao[6] == "Pendente"
            ]

            reposicoes_agendadas = [
                reposicao
                for reposicao in reposicoes
                if reposicao[6] == "Agendada"
            ]

            reposicoes_realizadas = [
                reposicao
                for reposicao in reposicoes
                if reposicao[6] == "Realizada"
            ]

            if (
                "mensagem_reposicao_editada"
                in st.session_state
            ):
                st.success(
                    st.session_state[
                        "mensagem_reposicao_editada"
                    ]
                )

                del st.session_state[
                    "mensagem_reposicao_editada"
                ]

            if (
                "mensagem_reposicao_excluida"
                in st.session_state
            ):
                st.success(
                    st.session_state[
                        "mensagem_reposicao_excluida"
                    ]
                )

                del st.session_state[
                    "mensagem_reposicao_excluida"
                ]

            def agrupar_por_aluno(lista_reposicoes):
                grupos = {}

                for reposicao in lista_reposicoes:
                    nome = reposicao[1]

                    if nome not in grupos:
                        grupos[nome] = []

                    grupos[nome].append(reposicao)

                return dict(
                    sorted(
                        grupos.items(),
                        key=lambda item: item[0].lower()
                    )
                )

            def mostrar_grupo_aluno(
                nome,
                lista_aluno,
                status_texto
            ):
                quantidade = len(lista_aluno)

                with st.expander(
                    f"{nome} ({quantidade})",
                    expanded=False
                ):
                    for indice, reposicao in enumerate(
                        lista_aluno,
                        start=1
                    ):
                        data_falta = reposicao[2]
                        motivo = reposicao[3] or ""
                        data_reposicao = reposicao[5]
                        dias_reposicao = reposicao[7]
                        horario_reposicao = reposicao[8]
                        observacao = reposicao[9] or ""

                        # Linha principal bem compacta
                        linha = (
                            f"**{indice}. Falta:** {data_falta}"
                        )

                        if data_reposicao:
                            linha += (
                                f" | **Reposição:** "
                                f"{data_reposicao}"
                            )

                        st.markdown(linha)

                        # Detalhes em uma única linha menor
                        detalhes = []

                        if motivo:
                            detalhes.append(
                                f"Motivo: {motivo}"
                            )

                        if dias_reposicao:
                            detalhes.append(
                                f"Turma: {dias_reposicao} - "
                                f"{horario_reposicao or ''}"
                            )

                        if observacao:
                            detalhes.append(
                                f"Obs.: {observacao}"
                            )

                        if detalhes:
                            st.caption(
                                " • ".join(detalhes)
                            )

                        # =========================
                        # PENDENTE:
                        # AGENDAR DIRETO NO QUADRO
                        # OU EXCLUIR
                        # =========================
                        if reposicao[6] == "Pendente":
                            chave_agendar = (
                                f"agendar_reposicao_aberta_"
                                f"{reposicao[0]}"
                            )

                            if chave_agendar not in st.session_state:
                                st.session_state[
                                    chave_agendar
                                ] = False

                            col_agendar, col_excluir = st.columns(2)

                            with col_agendar:
                                if st.button(
                                    "📅 Agendar",
                                    key=(
                                        f"abrir_agendar_reposicao_"
                                        f"{reposicao[0]}"
                                    ),
                                    use_container_width=True
                                ):
                                    st.session_state[
                                        chave_agendar
                                    ] = not st.session_state[
                                        chave_agendar
                                    ]

                            with col_excluir:
                                if st.button(
                                    "🗑️ Excluir",
                                    key=(
                                        f"excluir_reposicao_pendente_"
                                        f"{reposicao[0]}"
                                    ),
                                    use_container_width=True
                                ):
                                    # Não apagamos fisicamente o registro,
                                    # porque a sincronização automática
                                    # recriaria a reposição a partir da
                                    # ausência justificada.
                                    # Marcamos como Dispensada para ela
                                    # desaparecer das pendentes e não voltar.
                                    cursor.execute("""
                                        UPDATE reposicoes
                                        SET
                                            status = 'Dispensada',
                                            direito_reposicao = 'Não',
                                            data_reposicao = NULL,
                                            turma_reposicao_id = NULL,
                                            observacao = CASE
                                                WHEN observacao IS NULL
                                                     OR observacao = ''
                                                THEN
                                                    'Reposição dispensada'
                                                ELSE
                                                    observacao
                                                    || ' | Reposição dispensada'
                                            END
                                        WHERE id = ?
                                        AND status = 'Pendente'
                                    """, (
                                        reposicao[0],
                                    ))

                                    conn.commit()

                                    st.session_state[
                                        "mensagem_reposicao_editada"
                                    ] = (
                                        "✅ Reposição excluída "
                                        "da lista de pendentes."
                                    )

                                    st.rerun()

                            if st.session_state[chave_agendar]:
                                data_agendamento_direto = st.date_input(
                                    "Data da reposição",
                                    value=date.today(),
                                    key=(
                                        f"data_agendamento_direto_"
                                        f"{reposicao[0]}"
                                    )
                                )

                                dia_semana_agendamento = (
                                    data_agendamento_direto.weekday()
                                )

                                nomes_dias_agendamento = {
                                    0: "segunda-feira",
                                    1: "terça-feira",
                                    2: "quarta-feira",
                                    3: "quinta-feira",
                                    4: "sexta-feira",
                                    5: "sábado",
                                    6: "domingo"
                                }

                                nome_dia_agendamento = (
                                    nomes_dias_agendamento[
                                        dia_semana_agendamento
                                    ]
                                )

                                # Calcula a disponibilidade real da data:
                                # vagas fixas + faltas futuras - reposições já agendadas.
                                cursor.execute("""
                                    SELECT
                                        turma_id,
                                        COUNT(*)
                                    FROM ausencias_futuras
                                    WHERE data = ?
                                    GROUP BY turma_id
                                """, (
                                    str(data_agendamento_direto),
                                ))

                                ausencias_data_agendamento = {
                                    r[0]: (r[1] or 0)
                                    for r in cursor.fetchall()
                                }

                                cursor.execute("""
                                    SELECT
                                        turma_id,
                                        COUNT(DISTINCT aluno_id)
                                    FROM trancamentos_matricula
                                    WHERE status = 'Ativo'
                                    AND ? BETWEEN
                                        data_inicio
                                        AND COALESCE(
                                            data_fim_prevista,
                                            DATE '9999-12-31'
                                        )
                                    GROUP BY turma_id
                                """, (
                                    str(data_agendamento_direto),
                                ))

                                trancados_data_agendamento = {
                                    r[0]: (r[1] or 0)
                                    for r in cursor.fetchall()
                                }

                                cursor.execute("""
                                    SELECT
                                        turma_reposicao_id,
                                        COUNT(*)
                                    FROM reposicoes
                                    WHERE status = 'Agendada'
                                    AND data_reposicao = ?
                                    AND turma_reposicao_id IS NOT NULL
                                    GROUP BY turma_reposicao_id
                                """, (
                                    str(data_agendamento_direto),
                                ))

                                reposicoes_data_agendamento = {
                                    r[0]: (r[1] or 0)
                                    for r in cursor.fetchall()
                                }

                                turmas_agendamento_direto = []
                                data_reposicao_fechada = data_agendamento_direto in calendario_sem_aula()
                                if data_reposicao_fechada:
                                    st.warning("Data sem aula: escolha outro dia para a reposição.")

                                for turma in ([] if data_reposicao_fechada else turmas_edicao_reposicao):
                                    if (
                                        dia_semana_agendamento
                                        not in obter_dias_semana(
                                            turma[1]
                                        )
                                    ):
                                        continue

                                    limite_turma = int(turma[4] or 4)
                                    fixos_turma = int(turma[5] or 0)
                                    liberadas_turma = int(
                                        ausencias_data_agendamento.get(
                                            turma[0],
                                            0
                                        )
                                    )

                                    liberadas_turma += int(
                                        trancados_data_agendamento.get(
                                            turma[0],
                                            0
                                        )
                                    )
                                    repos_agendadas_turma = int(
                                        reposicoes_data_agendamento.get(
                                            turma[0],
                                            0
                                        )
                                    )

                                    ocupacao_turma = (
                                        max(
                                            fixos_turma - liberadas_turma,
                                            0
                                        )
                                        + repos_agendadas_turma
                                    )

                                    vagas_turma = max(
                                        limite_turma - ocupacao_turma,
                                        0
                                    )

                                    if vagas_turma > 0:
                                        turmas_agendamento_direto.append(
                                            (turma, vagas_turma)
                                        )

                                if len(
                                    turmas_agendamento_direto
                                ) == 0:
                                    st.warning(
                                        f"Não há vagas disponíveis para "
                                        f"{nome_dia_agendamento}."
                                    )

                                    turma_agendamento_id = None

                                else:
                                    opcoes_agendamento_direto = {
                                        (
                                            f"{item[0][2]} | "
                                            f"{item[0][1]} | "
                                            f"{item[1]} vaga(s) | "
                                            f"Instrutor: {item[0][3]}"
                                        ): item[0][0]
                                        for item
                                        in turmas_agendamento_direto
                                    }

                                    turma_agendamento = st.selectbox(
                                        (
                                            "Horário disponível "
                                            f"na {nome_dia_agendamento}"
                                        ),
                                        list(
                                            opcoes_agendamento_direto.keys()
                                        ),
                                        key=(
                                            f"turma_agendamento_direto_"
                                            f"{reposicao[0]}"
                                        )
                                    )

                                    turma_agendamento_id = (
                                        opcoes_agendamento_direto[
                                            turma_agendamento
                                        ]
                                    )

                                observacao_agendamento = st.text_input(
                                    "Observação",
                                    value=observacao,
                                    placeholder=(
                                        "Opcional"
                                    ),
                                    key=(
                                        f"observacao_agendamento_direto_"
                                        f"{reposicao[0]}"
                                    )
                                )

                                if (
                                    turma_agendamento_id is not None
                                    and st.button(
                                        "✅ Confirmar agendamento",
                                        key=(
                                            f"confirmar_agendamento_direto_"
                                            f"{reposicao[0]}"
                                        ),
                                        use_container_width=True
                                    )
                                ):
                                    cursor.execute("""
                                        UPDATE reposicoes
                                        SET
                                            data_reposicao = ?,
                                            turma_reposicao_id = ?,
                                            observacao = ?,
                                            status = 'Agendada'
                                        WHERE id = ?
                                        AND status = 'Pendente'
                                    """, (
                                        str(
                                            data_agendamento_direto
                                        ),
                                        turma_agendamento_id,
                                        observacao_agendamento,
                                        reposicao[0]
                                    ))

                                    conn.commit()

                                    st.session_state[
                                        "mensagem_reposicao_editada"
                                    ] = (
                                        "✅ Reposição agendada "
                                        "com sucesso!"
                                    )

                                    st.session_state[
                                        chave_agendar
                                    ] = False

                                    st.rerun()

                        # =========================
                        # AGENDADA:
                        # EDITAR OU CANCELAR
                        # =========================
                        if reposicao[6] == "Agendada":
                            chave_edicao = (
                                f"editar_reposicao_aberta_"
                                f"{reposicao[0]}"
                            )

                            if chave_edicao not in st.session_state:
                                st.session_state[chave_edicao] = False

                            col_editar, col_cancelar = st.columns(2)

                            with col_editar:
                                if st.button(
                                    "✏️ Editar",
                                    key=(
                                        f"abrir_edicao_reposicao_"
                                        f"{reposicao[0]}"
                                    ),
                                    use_container_width=True
                                ):
                                    st.session_state[
                                        chave_edicao
                                    ] = not st.session_state[
                                        chave_edicao
                                    ]

                            with col_cancelar:
                                if st.button(
                                    "↩️ Cancelar",
                                    key=(
                                        f"cancelar_agendamento_"
                                        f"{reposicao[0]}"
                                    ),
                                    use_container_width=True
                                ):
                                    cursor.execute("""
                                        UPDATE reposicoes
                                        SET
                                            data_reposicao = NULL,
                                            turma_reposicao_id = NULL,
                                            status = 'Pendente'
                                        WHERE id = ?
                                    """, (
                                        reposicao[0],
                                    ))

                                    conn.commit()

                                    st.session_state[
                                        "mensagem_reposicao_editada"
                                    ] = (
                                        "✅ Agendamento cancelado. "
                                        "A reposição voltou para Pendentes."
                                    )

                                    st.rerun()

                            if st.session_state[chave_edicao]:
                                try:
                                    data_atual_edicao = (
                                        datetime.strptime(
                                            str(data_reposicao),
                                            "%Y-%m-%d"
                                        ).date()
                                        if data_reposicao
                                        else date.today()
                                    )
                                except Exception:
                                    data_atual_edicao = date.today()

                                nova_data_reposicao = st.date_input(
                                    "Data",
                                    value=data_atual_edicao,
                                    key=(
                                        f"editar_data_reposicao_"
                                        f"{reposicao[0]}"
                                    )
                                )

                                # Filtra as turmas conforme o dia
                                # da nova data escolhida.
                                dia_semana_edicao = (
                                    nova_data_reposicao.weekday()
                                )

                                data_edicao_fechada = nova_data_reposicao in calendario_sem_aula()
                                if data_edicao_fechada:
                                    st.warning("Data sem aula: escolha outro dia para a reposição.")
                                turmas_edicao_data = [
                                    turma
                                    for turma
                                    in ([] if data_edicao_fechada else turmas_edicao_reposicao)
                                    if (
                                        dia_semana_edicao
                                        in obter_dias_semana(
                                            turma[1]
                                        )
                                    )
                                ]

                                opcoes_turmas_edicao_data = {
                                    (
                                        f"{t[2]} | "
                                        f"{t[1]} | "
                                        f"Instrutor: {t[3]}"
                                    ): t[0]
                                    for t
                                    in turmas_edicao_data
                                }

                                labels_turmas = list(
                                    opcoes_turmas_edicao_data.keys()
                                )

                                indice_turma_atual = 0

                                for (
                                    indice_turma,
                                    label_turma
                                ) in enumerate(
                                    labels_turmas
                                ):
                                    if (
                                        opcoes_turmas_edicao_data[
                                            label_turma
                                        ]
                                        == reposicao[10]
                                    ):
                                        indice_turma_atual = (
                                            indice_turma
                                        )
                                        break

                                if labels_turmas:
                                    nova_turma_reposicao = (
                                        st.selectbox(
                                            "Turma / horário",
                                            labels_turmas,
                                            index=indice_turma_atual,
                                            key=(
                                                f"editar_turma_reposicao_"
                                                f"{reposicao[0]}"
                                            )
                                        )
                                    )

                                    nova_turma_reposicao_id = (
                                        opcoes_turmas_edicao_data[
                                            nova_turma_reposicao
                                        ]
                                    )
                                else:
                                    st.warning(
                                        "Não há turmas cadastradas "
                                        "para esta data."
                                    )

                                    nova_turma_reposicao_id = None

                                nova_observacao = st.text_input(
                                    "Observação",
                                    value=observacao,
                                    key=(
                                        f"editar_observacao_reposicao_"
                                        f"{reposicao[0]}"
                                    )
                                )

                                if (
                                    nova_turma_reposicao_id
                                    is not None
                                    and st.button(
                                        "💾 Salvar",
                                        key=(
                                            f"salvar_edicao_reposicao_"
                                            f"{reposicao[0]}"
                                        ),
                                        use_container_width=True
                                    )
                                ):
                                    cursor.execute("""
                                        UPDATE reposicoes
                                        SET
                                            data_reposicao = ?,
                                            turma_reposicao_id = ?,
                                            observacao = ?,
                                            status = 'Agendada'
                                        WHERE id = ?
                                    """, (
                                        str(nova_data_reposicao),
                                        nova_turma_reposicao_id,
                                        nova_observacao,
                                        reposicao[0]
                                    ))

                                    conn.commit()

                                    st.session_state[
                                        "mensagem_reposicao_editada"
                                    ] = (
                                        "✅ Agendamento atualizado "
                                        "com sucesso!"
                                    )

                                    st.session_state[
                                        chave_edicao
                                    ] = False

                                    st.rerun()

                        if indice < quantidade:
                            st.divider()

            grupos_pendentes = agrupar_por_aluno(
                reposicoes_pendentes
            )

            grupos_agendadas = agrupar_por_aluno(
                reposicoes_agendadas
            )

            grupos_realizadas = agrupar_por_aluno(
                reposicoes_realizadas
            )

            col_pendentes, col_agendadas, col_realizadas = (
                st.columns(3)
            )

            with col_pendentes:
                st.markdown(
                    f"### 🔴 Pendentes "
                    f"({len(reposicoes_pendentes)})"
                )

                if len(reposicoes_pendentes) == 0:
                    st.caption(
                        "Nenhuma pendente."
                    )
                else:
                    for nome, lista_aluno in grupos_pendentes.items():
                        mostrar_grupo_aluno(
                            nome,
                            lista_aluno,
                            "🔴 Pendente"
                        )

            with col_agendadas:
                st.markdown(
                    f"### 🟠 Agendadas "
                    f"({len(reposicoes_agendadas)})"
                )

                if len(reposicoes_agendadas) == 0:
                    st.caption(
                        "Nenhuma agendada."
                    )
                else:
                    for nome, lista_aluno in grupos_agendadas.items():
                        mostrar_grupo_aluno(
                            nome,
                            lista_aluno,
                            "🟠 Agendada"
                        )

            with col_realizadas:
                st.markdown(
                    f"### 🟢 Realizadas "
                    f"({len(reposicoes_realizadas)})"
                )

                if len(reposicoes_realizadas) == 0:
                    st.caption(
                        "Nenhuma realizada."
                    )
                else:
                    for nome, lista_aluno in grupos_realizadas.items():
                        mostrar_grupo_aluno(
                            nome,
                            lista_aluno,
                            "🟢 Realizada"
                        )


    # =========================
    # ADIANTAR AULA
    # =========================
    # =========================
    # AUSÊNCIA FUTURA
    # =========================
    elif secao_presencas == "📅 Ausência futura":
        st.subheader("📅 Ausência futura")

        st.caption(
            "Registre quando um aluno avisar antecipadamente que não virá. "
            "A vaga ficará disponível automaticamente no Mapa de vagas."
        )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ausencias_futuras
            (
                id SERIAL PRIMARY KEY,
                aluno_id INTEGER NOT NULL,
                turma_id INTEGER NOT NULL,
                data DATE NOT NULL,
                observacao TEXT,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (aluno_id, data)
            )
        """)

        col_nova_ausencia, col_ausencias_registradas = st.columns(2)

        with col_nova_ausencia:
            with st.container(border=True):
                st.markdown("### ➕ Informar ausência")

                cursor.execute("""
                    SELECT
                        a.id,
                        a.nome,
                        a.turma_id,
                        t.dias,
                        t.horario
                    FROM alunos a
                    INNER JOIN turmas t
                        ON t.id = a.turma_id
                    ORDER BY a.nome
                """)

                alunos_ausencia_futura = cursor.fetchall()

                opcoes_ausencia_futura = {
                    f"{a[1]} | {a[3]} - {a[4]}": a
                    for a in alunos_ausencia_futura
                }

                if len(opcoes_ausencia_futura) == 0:
                    st.info("Nenhum aluno com turma cadastrada.")
                else:
                    aluno_ausencia_label = st.selectbox(
                        "Aluno",
                        list(opcoes_ausencia_futura.keys()),
                        index=None,
                        placeholder="Selecione o aluno",
                        key="aluno_ausencia_futura"
                    )

                    data_ausencia_futura = st.date_input(
                        "Data em que não virá",
                        value=datetime.now(ZoneInfo("America/Bahia")).date(),
                        min_value=datetime.now(ZoneInfo("America/Bahia")).date(),
                        key="data_ausencia_futura"
                    )

                    observacao_ausencia_futura = st.text_input(
                        "Observação",
                        placeholder="Opcional",
                        key="observacao_ausencia_futura"
                    )

                    pode_salvar_ausencia = False
                    dados_aluno_ausencia = None

                    if aluno_ausencia_label:
                        dados_aluno_ausencia = opcoes_ausencia_futura[
                            aluno_ausencia_label
                        ]

                        if data_ausencia_futura in calendario_sem_aula():
                            st.warning("Não há aula nesta data. Não é necessário lançar ausência.")
                        elif (
                            data_ausencia_futura.weekday()
                            in obter_dias_semana(
                                dados_aluno_ausencia[3]
                            )
                        ):
                            pode_salvar_ausencia = True
                            st.success(
                                f"✅ Turma: {dados_aluno_ausencia[3]} - "
                                f"{dados_aluno_ausencia[4]}"
                            )

                            antecedencia_ausencia = (
                                calcular_antecedencia_aula(
                                    data_ausencia_futura,
                                    dados_aluno_ausencia[4]
                                )
                            )

                            if antecedencia_ausencia is None:
                                st.warning(
                                    "Não consegui identificar o horário "
                                    "da turma para calcular as 4 horas."
                                )
                            elif antecedencia_ausencia >= timedelta(hours=4):
                                horas_antecedencia = int(
                                    antecedencia_ausencia.total_seconds()
                                    // 3600
                                )
                                st.info(
                                    f"✅ Com direito à reposição — aviso "
                                    f"com aproximadamente {horas_antecedencia}h "
                                    f"de antecedência."
                                )
                            else:
                                st.warning(
                                    "⚠️ Sem direito à reposição: o aviso "
                                    "está sendo feito com menos de 4 horas "
                                    "de antecedência. A vaga ainda será "
                                    "liberada no mapa."
                                )
                        else:
                            st.warning(
                                "Essa data não corresponde aos dias "
                                "da turma regular desse aluno."
                            )

                    if (
                        pode_salvar_ausencia
                        and st.button(
                            "✅ Liberar vaga",
                            key="salvar_ausencia_futura",
                            use_container_width=True
                        )
                    ):
                        cursor.execute("""
                            INSERT INTO ausencias_futuras
                            (
                                aluno_id,
                                turma_id,
                                data,
                                observacao
                            )
                            VALUES (?, ?, ?, ?)
                            ON CONFLICT (aluno_id, data)
                            DO UPDATE SET
                                turma_id = EXCLUDED.turma_id,
                                observacao = EXCLUDED.observacao
                        """, (
                            dados_aluno_ausencia[0],
                            dados_aluno_ausencia[2],
                            str(data_ausencia_futura),
                            observacao_ausencia_futura
                        ))

                        antecedencia_salvar = calcular_antecedencia_aula(
                            data_ausencia_futura,
                            dados_aluno_ausencia[4]
                        )

                        direito_reposicao_4h = (
                            antecedencia_salvar is not None
                            and antecedencia_salvar >= timedelta(hours=4)
                        )

                        if direito_reposicao_4h:
                            cursor.execute("""
                                SELECT id, status
                                FROM reposicoes
                                WHERE aluno_id = ?
                                AND data_falta = ?
                                ORDER BY id DESC
                                LIMIT 1
                            """, (
                                dados_aluno_ausencia[0],
                                str(data_ausencia_futura)
                            ))

                            reposicao_futura_existente = cursor.fetchone()

                            if reposicao_futura_existente is None:
                                cursor.execute("""
                                    INSERT INTO reposicoes
                                    (
                                        aluno_id,
                                        data_falta,
                                        motivo,
                                        direito_reposicao,
                                        data_reposicao,
                                        status,
                                        turma_reposicao_id,
                                        observacao
                                    )
                                    VALUES (?, ?, ?, 'Sim', NULL, 'Pendente', NULL, ?)
                                """, (
                                    dados_aluno_ausencia[0],
                                    str(data_ausencia_futura),
                                    observacao_ausencia_futura
                                    or "Ausência avisada com antecedência",
                                    "Gerada por ausência futura — aviso com 4h ou mais"
                                ))
                            elif reposicao_futura_existente[1] not in (
                                "Realizada",
                                "Dispensada"
                            ):
                                cursor.execute("""
                                    UPDATE reposicoes
                                    SET
                                        direito_reposicao = 'Sim',
                                        status = 'Pendente',
                                        data_reposicao = NULL,
                                        turma_reposicao_id = NULL,
                                        observacao =
                                            'Gerada por ausência futura — aviso com 4h ou mais'
                                    WHERE id = ?
                                """, (
                                    reposicao_futura_existente[0],
                                ))

                            st.success(
                                "✅ Ausência registrada, vaga liberada e "
                                "reposição adicionada à lista de pendentes."
                            )
                        else:
                            # Se não houver 4h de antecedência, não deixa uma
                            # reposição automática pendente para essa ausência futura.
                            cursor.execute("""
                                DELETE FROM reposicoes
                                WHERE aluno_id = ?
                                AND data_falta = ?
                                AND status = 'Pendente'
                                AND observacao LIKE 'Gerada por ausência futura%'
                            """, (
                                dados_aluno_ausencia[0],
                                str(data_ausencia_futura)
                            ))

                            st.success(
                                "✅ Ausência registrada e vaga liberada. "
                                "Sem direito à reposição por ter menos de "
                                "4 horas de antecedência."
                            )

                        st.rerun()

        with col_ausencias_registradas:
            with st.container(border=True):
                st.markdown("### 📋 Vagas já liberadas")
                hoje_ausencia = datetime.now(ZoneInfo("America/Bahia")).date()
                filtro_ausencia = st.radio("Período", ["Todas", "Hoje", "Futuras", "Anteriores"], horizontal=True, key="filtro_ausencias")
                busca_ausencia = st.text_input("Pesquisar aluno", key="busca_ausencias")
                cursor.execute("""
                    SELECT af.id, COALESCE(a.nome, 'Aluno #' || af.aluno_id::text),
                           af.data, t.dias, t.horario, af.observacao,
                           af.criado_em, af.aluno_id, af.turma_id
                    FROM ausencias_futuras af
                    LEFT JOIN alunos a ON a.id = af.aluno_id
                    LEFT JOIN turmas t ON t.id = af.turma_id
                    ORDER BY af.data DESC, t.horario, a.nome
                """)
                registros = cursor.fetchall()
                for af in registros:
                    if busca_ausencia.casefold() not in af[1].casefold():
                        continue
                    if filtro_ausencia == "Hoje" and af[2] != hoje_ausencia:
                        continue
                    if filtro_ausencia == "Futuras" and af[2] <= hoje_ausencia:
                        continue
                    if filtro_ausencia == "Anteriores" and af[2] >= hoje_ausencia:
                        continue
                    with st.container(border=True):
                        st.markdown(f"**{af[1]}**")
                        st.caption(f"{af[2]:%d/%m/%Y} • {af[4]} • {af[3]}")
                        st.caption(f"Lançado em: {af[6]:%d/%m/%Y %H:%M} (horário registrado no banco)" if af[6] else "Data de lançamento indisponível")
                        if af[5]:
                            st.caption(af[5])
                        mostrar_cancelamento_ausencia(af[0], af[7], af[8], af[2], "lista")
                if not registros:
                    st.caption("Nenhuma ausência registrada.")

    elif secao_presencas == "⏩ Adiantar aula":
        st.subheader("⏩ Adiantar aula")

        st.caption(
            "Use para adiantar uma aula ou trocar o aluno de horário "
            "na mesma data. A turma fixa do aluno não será alterada."
        )

        cursor.execute("""
            SELECT
                a.id,
                a.nome,
                a.turma_id,
                t.dias,
                t.horario
            FROM alunos a
            INNER JOIN turmas t
                ON t.id = a.turma_id
            ORDER BY a.nome
        """)

        alunos_antecipacao = cursor.fetchall()

        opcoes_alunos_antecipacao = {
            f"{a[1]} | {a[3]} - {a[4]}": a
            for a in alunos_antecipacao
        }

        col_ant_1, col_ant_2 = st.columns(2)

        with col_ant_1:
            with st.container(border=True):
                st.markdown("### Nova antecipação")

                aluno_antecipacao_label = st.selectbox(
                    "Aluno",
                    list(opcoes_alunos_antecipacao.keys()),
                    index=None,
                    placeholder="Selecione o aluno",
                    key="aluno_antecipacao"
                )

                dados_aluno_antecipacao = None

                if aluno_antecipacao_label:
                    dados_aluno_antecipacao = (
                        opcoes_alunos_antecipacao[
                            aluno_antecipacao_label
                        ]
                    )

                data_original_antecipacao = st.date_input(
                    "Aula que será adiantada",
                    value=date.today() + timedelta(days=1),
                    min_value=date.today(),
                    key="data_original_antecipacao"
                )

                data_antecipada = st.date_input(
                    "Data em que fará a aula",
                    value=date.today(),
                    max_value=data_original_antecipacao,
                    key="data_aula_antecipada"
                )

                turma_destino_id = None

                if dados_aluno_antecipacao:
                    if data_original_antecipacao in calendario_sem_aula() or data_antecipada in calendario_sem_aula():
                        st.warning("A aula original e o horário antecipado precisam estar em dias com aula.")
                    elif (
                        data_original_antecipacao.weekday()
                        not in obter_dias_semana(
                            dados_aluno_antecipacao[3]
                        )
                    ):
                        st.warning(
                            "A data da aula original não corresponde "
                            "aos dias da turma regular do aluno."
                        )
                    elif data_antecipada > data_original_antecipacao:
                        st.warning(
                            "A nova aula não pode acontecer depois "
                            "da aula original."
                        )
                    else:
                        dia_destino = data_antecipada.weekday()

                        cursor.execute("""
                            SELECT
                                t.id,
                                t.dias,
                                t.horario,
                                t.instrutor,
                                COALESCE(t.limite_alunos, 4),
                                COUNT(a.id) AS total_fixos
                            FROM turmas t
                            LEFT JOIN alunos a
                                ON a.turma_id = t.id
                            GROUP BY
                                t.id,
                                t.dias,
                                t.horario,
                                t.instrutor,
                                t.limite_alunos
                            ORDER BY t.horario
                        """)

                        turmas_destino = cursor.fetchall()

                        cursor.execute("""
                            SELECT
                                turma_id,
                                COUNT(*)
                            FROM ausencias_futuras
                            WHERE data = ?
                            GROUP BY turma_id
                        """, (
                            str(data_antecipada),
                        ))

                        ausencias_destino = {
                            r[0]: (r[1] or 0)
                            for r in cursor.fetchall()
                        }

                        cursor.execute("""
                            SELECT
                                turma_reposicao_id,
                                COUNT(*)
                            FROM reposicoes
                            WHERE status = 'Agendada'
                            AND data_reposicao = ?
                            AND turma_reposicao_id IS NOT NULL
                            GROUP BY turma_reposicao_id
                        """, (
                            str(data_antecipada),
                        ))

                        repos_destino = {
                            r[0]: (r[1] or 0)
                            for r in cursor.fetchall()
                        }

                        cursor.execute("""
                            SELECT
                                turma_antecipada_id,
                                COUNT(*)
                            FROM antecipacoes_aulas
                            WHERE status = 'Agendada'
                            AND data_antecipada = ?
                            GROUP BY turma_antecipada_id
                        """, (
                            str(data_antecipada),
                        ))

                        antecipacoes_destino = {
                            r[0]: (r[1] or 0)
                            for r in cursor.fetchall()
                        }

                        cursor.execute("""
                            SELECT
                                turma_id,
                                COUNT(DISTINCT aluno_id)
                            FROM trancamentos_matricula
                            WHERE status = 'Ativo'
                            AND ? BETWEEN
                                data_inicio
                                AND COALESCE(
                                    data_fim_prevista,
                                    DATE '9999-12-31'
                                )
                            GROUP BY turma_id
                        """, (
                            str(data_antecipada),
                        ))

                        trancados_destino = {
                            r[0]: (r[1] or 0)
                            for r in cursor.fetchall()
                        }

                        opcoes_turmas_destino = {}

                        for turma_destino in turmas_destino:
                            if (
                                dia_destino
                                not in obter_dias_semana(
                                    turma_destino[1]
                                )
                            ):
                                continue

                            # Se for troca no mesmo dia, não oferece
                            # a própria turma/horário original do aluno.
                            if (
                                data_antecipada
                                == data_original_antecipacao
                                and turma_destino[0]
                                == dados_aluno_antecipacao[2]
                            ):
                                continue

                            limite_destino = int(
                                turma_destino[4] or 4
                            )
                            fixos_destino = int(
                                turma_destino[5] or 0
                            )

                            liberadas_destino = (
                                int(
                                    ausencias_destino.get(
                                        turma_destino[0],
                                        0
                                    )
                                )
                                + int(
                                    trancados_destino.get(
                                        turma_destino[0],
                                        0
                                    )
                                )
                            )

                            ocupacao_destino = (
                                max(
                                    fixos_destino
                                    - liberadas_destino,
                                    0
                                )
                                + int(
                                    repos_destino.get(
                                        turma_destino[0],
                                        0
                                    )
                                )
                                + int(
                                    antecipacoes_destino.get(
                                        turma_destino[0],
                                        0
                                    )
                                )
                            )

                            vagas_destino = max(
                                limite_destino
                                - ocupacao_destino,
                                0
                            )

                            if vagas_destino > 0:
                                label_destino = (
                                    f"{turma_destino[2]} | "
                                    f"{turma_destino[1]} | "
                                    f"{vagas_destino} vaga(s) | "
                                    f"{turma_destino[3]}"
                                )

                                opcoes_turmas_destino[
                                    label_destino
                                ] = turma_destino[0]

                        if not opcoes_turmas_destino:
                            st.warning(
                                "Não há horários com vaga nessa data."
                            )
                        else:
                            texto_horario_destino = (
                                "Novo horário neste dia"
                                if data_antecipada
                                == data_original_antecipacao
                                else "Horário para antecipar"
                            )

                            turma_destino_label = st.selectbox(
                                texto_horario_destino,
                                list(
                                    opcoes_turmas_destino.keys()
                                ),
                                key="turma_destino_antecipacao"
                            )

                            turma_destino_id = (
                                opcoes_turmas_destino[
                                    turma_destino_label
                                ]
                            )

                observacao_antecipacao = st.text_input(
                    "Observação",
                    placeholder="Opcional",
                    key="observacao_antecipacao"
                )

                if (
                    dados_aluno_antecipacao
                    and turma_destino_id is not None
                    and data_antecipada <= data_original_antecipacao
                    and st.button(
                        (
                            "🔄 Trocar horário desta aula"
                            if data_antecipada
                            == data_original_antecipacao
                            else "⏩ Agendar aula antecipada"
                        ),
                        key="agendar_antecipacao",
                        use_container_width=True
                    )
                ):
                    cursor.execute("""
                        SELECT id
                        FROM antecipacoes_aulas
                        WHERE aluno_id = ?
                        AND data_original = ?
                        AND status IN ('Agendada', 'Realizada')
                        LIMIT 1
                    """, (
                        dados_aluno_antecipacao[0],
                        str(data_original_antecipacao)
                    ))

                    antecipacao_existente = cursor.fetchone()

                    if antecipacao_existente:
                        st.warning(
                            "Já existe uma antecipação registrada "
                            "para essa aula."
                        )
                    else:
                        cursor.execute("""
                            INSERT INTO antecipacoes_aulas
                            (
                                aluno_id,
                                turma_original_id,
                                data_original,
                                turma_antecipada_id,
                                data_antecipada,
                                status,
                                observacao
                            )
                            VALUES (?, ?, ?, ?, ?, 'Agendada', ?)
                        """, (
                            dados_aluno_antecipacao[0],
                            dados_aluno_antecipacao[2],
                            str(data_original_antecipacao),
                            turma_destino_id,
                            str(data_antecipada),
                            observacao_antecipacao
                        ))

                        if (
                            data_antecipada
                            == data_original_antecipacao
                        ):
                            st.success(
                                "✅ Horário desta aula alterado. "
                                "A turma fixa do aluno continua a mesma."
                            )
                        else:
                            st.success(
                                "✅ Aula antecipada agendada."
                            )
                        st.rerun()

        with col_ant_2:
            with st.container(border=True):
                st.markdown("### Controle de antecipações")
                filtro_ant = st.selectbox("Situação", ["Todas", "Agendada", "Realizada", "Cancelada"], key="filtro_hist_ant")
                busca_ant = st.text_input("Pesquisar aluno", key="busca_hist_ant")
                cursor.execute("""
                    SELECT aa.id, aa.aluno_id, a.nome, aa.data_original,
                           aa.data_antecipada, td.horario, td.dias, aa.status,
                           tor.horario, aa.criado_em, aa.turma_original_id,
                           aa.turma_antecipada_id
                    FROM antecipacoes_aulas aa
                    LEFT JOIN alunos a ON a.id=aa.aluno_id
                    LEFT JOIN turmas td ON td.id=aa.turma_antecipada_id
                    LEFT JOIN turmas tor ON tor.id=aa.turma_original_id
                    ORDER BY aa.data_antecipada DESC, td.horario
                """)
                registros_ant = [r for r in cursor.fetchall()
                    if (filtro_ant == "Todas" or r[7] == filtro_ant)
                    and busca_ant.casefold().strip() in str(r[2] or r[1]).casefold()]
                if not registros_ant:
                    st.caption("Nenhuma antecipação encontrada.")
                for ant in registros_ant:
                    with st.expander(f"{ant[2] or 'Aluno #' + str(ant[1])} | {ant[4]:%d/%m/%Y} | {ant[7]}"):
                        st.write(f"**Aula original:** {ant[3]:%d/%m/%Y} | {ant[8] or 'Horário indisponível'}")
                        st.write(f"**Novo horário:** {ant[4]:%d/%m/%Y} | {ant[5] or 'Horário indisponível'}")
                        st.caption(f"Lançado em: {ant[9]:%d/%m/%Y %H:%M}" if ant[9] else "Lançamento sem data registrada")
                        if ant[7] in ('Agendada', 'Realizada'):
                            mostrar_cancelamento_antecipacao(ant[0], ant[1], ant[10], ant[3], ant[11], ant[4], "historico")

    # =========================
    # MAPA DE VAGAS
    # =========================
    elif secao_presencas == "🔎 Mapa de vagas":
        st.subheader("🔎 Mapa de vagas para reposição")

        st.caption(
            "Consulte rapidamente os horários com encaixe disponível. "
            "O cálculo considera vagas fixas, ausências futuras já registradas, "
            "trancamentos e reposições já agendadas."
        )

        # A tabela continua existindo para preservar ausências futuras
        # que já tenham sido registradas anteriormente.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ausencias_futuras
            (
                id SERIAL PRIMARY KEY,
                aluno_id INTEGER NOT NULL,
                turma_id INTEGER NOT NULL,
                data DATE NOT NULL,
                observacao TEXT,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (aluno_id, data)
            )
        """)

        conn.commit()

        col_filtro_1, col_filtro_2 = st.columns([1, 2])

        with col_filtro_1:
            horizonte_vagas = st.selectbox(
                "Mostrar próximos",
                [7, 14, 30],
                index=1,
                format_func=lambda x: f"{x} dias",
                key="horizonte_mapa_vagas"
            )

        inicio_mapa_vagas = datetime.now(ZoneInfo("America/Bahia")).date()

        fim_mapa_vagas = (
            inicio_mapa_vagas
            + timedelta(days=horizonte_vagas - 1)
        )

        cursor.execute("""
            SELECT
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                COALESCE(t.limite_alunos, 4),
                COUNT(a.id) AS total_fixos
            FROM turmas t
            LEFT JOIN alunos a
                ON a.turma_id = t.id
            GROUP BY
                t.id,
                t.dias,
                t.horario,
                t.instrutor,
                t.limite_alunos
            ORDER BY t.horario
        """)

        turmas_mapa_vagas = cursor.fetchall()

        cursor.execute("""
            SELECT
                turma_id,
                data,
                COUNT(DISTINCT aluno_id)
            FROM (
                SELECT turma_id, data, aluno_id FROM ausencias_futuras
                UNION
                SELECT turma_original_id, data_original, aluno_id FROM antecipacoes_aulas
                WHERE status IN ('Agendada','Realizada')
            ) liberacoes
            WHERE data BETWEEN ? AND ?
            GROUP BY turma_id, data
        """, (
            str(inicio_mapa_vagas),
            str(fim_mapa_vagas)
        ))

        ausencias_por_turma_data = {
            (r[0], str(r[1])[:10]): (r[2] or 0)
            for r in cursor.fetchall()
        }

        # Trancamentos também liberam a vaga temporariamente.
        cursor.execute("""
            SELECT
                aluno_id,
                turma_id,
                data_inicio,
                data_fim_prevista
            FROM trancamentos_matricula
            WHERE status = 'Ativo'
            AND data_inicio <= ?
            AND (
                data_fim_prevista IS NULL
                OR data_fim_prevista >= ?
            )
        """, (
            str(fim_mapa_vagas),
            str(inicio_mapa_vagas)
        ))

        trancamentos_mapa_vagas = cursor.fetchall()

        cursor.execute("""
            SELECT
                turma_reposicao_id,
                data_reposicao,
                COUNT(*)
            FROM reposicoes
            WHERE status = 'Agendada'
            AND data_reposicao BETWEEN ? AND ?
            AND turma_reposicao_id IS NOT NULL
            GROUP BY turma_reposicao_id, data_reposicao
        """, (
            str(inicio_mapa_vagas),
            str(fim_mapa_vagas)
        ))

        reposicoes_por_turma_data = {
            (r[0], str(r[1])[:10]): (r[2] or 0)
            for r in cursor.fetchall()
        }

        # Antecipações já agendadas também ocupam vaga.
        cursor.execute("""
            SELECT
                turma_antecipada_id,
                data_antecipada,
                COUNT(*)
            FROM antecipacoes_aulas
            WHERE status = 'Agendada'
            AND data_antecipada BETWEEN ? AND ?
            GROUP BY turma_antecipada_id, data_antecipada
        """, (
            str(inicio_mapa_vagas),
            str(fim_mapa_vagas)
        ))

        antecipacoes_por_turma_data = {
            (r[0], str(r[1])[:10]): (r[2] or 0)
            for r in cursor.fetchall()
        }

        dias_sem_aula_mapa = {
            dia.isoformat() for dia in calendario_sem_aula()
            if inicio_mapa_vagas <= dia <= fim_mapa_vagas
        }

        disponibilidade_por_data = {}
        total_encaixes_disponiveis = 0

        data_mapa = inicio_mapa_vagas

        while data_mapa <= fim_mapa_vagas:
            chave_data = str(data_mapa)

            if chave_data not in dias_sem_aula_mapa:
                vagas_do_dia = []

                for turma_mapa in turmas_mapa_vagas:
                    if (
                        data_mapa.weekday()
                        not in obter_dias_semana(
                            turma_mapa[1]
                        )
                    ):
                        continue

                    turma_id_mapa = turma_mapa[0]
                    limite_mapa = int(
                        turma_mapa[4] or 4
                    )
                    fixos_mapa = int(
                        turma_mapa[5] or 0
                    )

                    liberadas_mapa = int(
                        ausencias_por_turma_data.get(
                            (
                                turma_id_mapa,
                                chave_data
                            ),
                            0
                        )
                    )

                    alunos_trancados_data = set()

                    for trancamento_mapa in (
                        trancamentos_mapa_vagas
                    ):
                        if (
                            trancamento_mapa[1]
                            != turma_id_mapa
                        ):
                            continue

                        inicio_trancamento_mapa = (
                            trancamento_mapa[2]
                        )

                        fim_trancamento_mapa = (
                            trancamento_mapa[3]
                        )

                        if (
                            data_mapa
                            >= inicio_trancamento_mapa
                            and (
                                fim_trancamento_mapa
                                is None
                                or data_mapa
                                <= fim_trancamento_mapa
                            )
                        ):
                            alunos_trancados_data.add(
                                trancamento_mapa[0]
                            )

                    liberadas_mapa += len(
                        alunos_trancados_data
                    )

                    repos_agendadas_mapa = int(
                        reposicoes_por_turma_data.get(
                            (
                                turma_id_mapa,
                                chave_data
                            ),
                            0
                        )
                    )

                    antecipacoes_agendadas_mapa = int(
                        antecipacoes_por_turma_data.get(
                            (
                                turma_id_mapa,
                                chave_data
                            ),
                            0
                        )
                    )

                    fixos_presentes_estimados = max(
                        fixos_mapa - liberadas_mapa,
                        0
                    )

                    ocupacao_estimada = (
                        fixos_presentes_estimados
                        + repos_agendadas_mapa
                        + antecipacoes_agendadas_mapa
                    )

                    vagas_disponiveis_mapa = max(
                        limite_mapa
                        - ocupacao_estimada,
                        0
                    )

                    if vagas_disponiveis_mapa > 0:
                        vagas_do_dia.append(
                            (
                                turma_mapa,
                                vagas_disponiveis_mapa,
                                liberadas_mapa,
                                repos_agendadas_mapa,
                                antecipacoes_agendadas_mapa
                            )
                        )

                        total_encaixes_disponiveis += (
                            vagas_disponiveis_mapa
                        )

                if vagas_do_dia:
                    disponibilidade_por_data[
                        data_mapa
                    ] = vagas_do_dia

            data_mapa += timedelta(days=1)

        st.metric(
            "🪑 Encaixes disponíveis no período",
            total_encaixes_disponiveis
        )

        if len(disponibilidade_por_data) == 0:
            st.info(
                "Nenhuma vaga disponível nesse período."
            )

        else:
            nomes_semana_mapa = [
                "Seg", "Ter", "Qua", "Qui",
                "Sex", "Sáb", "Dom"
            ]

            st.caption("Horários disponíveis por dia. Os detalhes aparecem abaixo de cada horário.")
            linhas_mapa = ["""<style>
            .mapa-vagas-lista {display:flex;flex-direction:column;gap:6px;}
            .mapa-vagas-dia {display:flex;align-items:flex-start;gap:12px;padding:9px 0;border-bottom:1px solid #a0a0a044;}
            .mapa-vagas-data {flex:0 0 110px;font-weight:600;font-size:0.9rem;}
            .mapa-vagas-total {display:block;font-size:0.75rem;font-weight:400;opacity:.8;}
            .mapa-vagas-horarios {display:flex;flex:1;flex-wrap:wrap;gap:6px;min-width:0;}
            .mapa-vagas-item {border:1px solid #a0a0a055;border-radius:7px;padding:5px 9px;min-width:110px;}
            .mapa-vagas-num {background:#e1f2e5;color:#21633c;border-radius:4px;padding:2px 5px;font-size:.75rem;font-weight:600;white-space:nowrap;}
            .mapa-vagas-detalhe {display:block;font-size:.72rem;line-height:1.35;opacity:.85;}
            @media(max-width:600px){.mapa-vagas-dia{flex-direction:column;gap:5px;}.mapa-vagas-data{flex:auto;}.mapa-vagas-total{display:inline;margin-left:8px;}.mapa-vagas-item{min-width:100px;}}
            </style><div class="mapa-vagas-lista">"""]
            for data_disp, vagas_data in sorted(disponibilidade_por_data.items()):
                total_vagas_data = sum(v[1] for v in vagas_data)
                linhas_mapa.append(
                    f'<div class="mapa-vagas-dia"><div class="mapa-vagas-data">'
                    f'{nomes_semana_mapa[data_disp.weekday()]} {data_disp:%d/%m}'
                    f'<span class="mapa-vagas-total">{total_vagas_data} vaga(s)</span></div>'
                    '<div class="mapa-vagas-horarios">'
                )
                for turma_disp, vagas_disp, liberadas_disp, repos_disp, antecipacoes_disp in vagas_data:
                    detalhes_vaga = []
                    vagas_fixadas = max(int(turma_disp[4] or 4) - int(turma_disp[5] or 0), 0)
                    if vagas_fixadas > 0:
                        detalhes_vaga.append(f"{vagas_fixadas} fixa(s)")
                    if liberadas_disp > 0:
                        detalhes_vaga.append(f"{liberadas_disp} liberada(s)")
                    if repos_disp > 0:
                        detalhes_vaga.append(f"{repos_disp} rep.")
                    if antecipacoes_disp > 0:
                        detalhes_vaga.append(f"{antecipacoes_disp} ant.")
                    horario = html.escape(str(turma_disp[2]))
                    dias = html.escape(str(turma_disp[1] or ""))
                    detalhes = html.escape(" • ".join(detalhes_vaga))
                    linhas_mapa.append(
                        f'<div class="mapa-vagas-item"><strong>{horario}</strong> '
                        f'<span class="mapa-vagas-num">{vagas_disp} vaga(s)</span>'
                        f'<span class="mapa-vagas-detalhe">{dias}</span>'
                        f'<span class="mapa-vagas-detalhe">{detalhes}</span></div>'
                    )
                linhas_mapa.append('</div></div>')
            linhas_mapa.append('</div>')
            st.markdown("".join(linhas_mapa), unsafe_allow_html=True)


        # =========================
        # SINCRONIZA AUSÊNCIAS JUSTIFICADAS
        # SEM REGISTRO DE REPOSIÇÃO
        # =========================
        cursor.execute("""
            INSERT INTO reposicoes
            (
                aluno_id,
                data_falta,
                motivo,
                direito_reposicao,
                data_reposicao,
                status,
                turma_reposicao_id,
                observacao
            )
            SELECT
                p.aluno_id,
                p.data,
                'Ausência justificada',
                'Sim',
                NULL,
                'Pendente',
                NULL,
                'Gerada automaticamente pela chamada'
            FROM presencas p
            WHERE p.status = 'Ausência justificada'
            AND NOT EXISTS (
                SELECT 1
                FROM reposicoes r
                WHERE r.aluno_id = p.aluno_id
                AND r.data_falta = p.data
            )
        """)

        conn.commit()


elif menu == "💰 Financeiro":
    if not st.session_state.get("financeiro_desconto_schema_v1"):
        cursor.execute("ALTER TABLE financeiro ADD COLUMN IF NOT EXISTS valor_original NUMERIC(12,2)")
        cursor.execute("ALTER TABLE financeiro ADD COLUMN IF NOT EXISTS observacao_desconto TEXT")
        st.session_state["financeiro_desconto_schema_v1"] = True
    st.title("Financeiro")

    from datetime import date

    # =========================
    # QUADROS-RESUMO FINANCEIROS
    # =========================
    hoje_fin_quadro = date.today()
    inicio_mes_fin_quadro = hoje_fin_quadro.replace(day=1)

    cursor.execute("""
        SELECT COALESCE(SUM(valor_liquido), 0)
        FROM financeiro
        WHERE status = 'Pago'
        AND data_pagamento BETWEEN ? AND ?
    """, (
        str(inicio_mes_fin_quadro),
        str(hoje_fin_quadro)
    ))

    recebido_mes_quadro = float(
        cursor.fetchone()[0] or 0
    )

    # Dias sem aula para cálculo dos ciclos
    dias_sem_aula_fin_quadro = calendario_sem_aula()

    cursor.execute("""
        SELECT
            a.id,
            a.nome,
            t.dias,
            f.data_inicio_ciclo,
            f.plano
        FROM alunos a
        INNER JOIN turmas t
            ON t.id = a.turma_id
        LEFT JOIN LATERAL (
            SELECT
                data_inicio_ciclo,
                plano
            FROM financeiro
            WHERE aluno_id = a.id
            AND data_inicio_ciclo IS NOT NULL
            ORDER BY
                data_inicio_ciclo DESC,
                id DESC
            LIMIT 1
        ) f ON TRUE
        WHERE a.turma_id IS NOT NULL
        ORDER BY a.nome
    """)

    dados_vencimentos_quadro = cursor.fetchall()

    alunos_a_vencer_quadro = []
    alunos_atrasados_quadro = []

    for registro_fin_quadro in dados_vencimentos_quadro:
        nome_fin_quadro = registro_fin_quadro[1]
        dias_turma_fin_quadro = registro_fin_quadro[2]
        inicio_ciclo_fin_quadro = registro_fin_quadro[3]
        plano_fin_quadro = registro_fin_quadro[4] or "8 aulas"

        if not inicio_ciclo_fin_quadro:
            continue

        if isinstance(
            inicio_ciclo_fin_quadro,
            datetime
        ):
            inicio_ciclo_fin_quadro = (
                inicio_ciclo_fin_quadro.date()
            )
        elif not isinstance(
            inicio_ciclo_fin_quadro,
            date
        ):
            try:
                inicio_ciclo_fin_quadro = (
                    datetime.strptime(
                        str(inicio_ciclo_fin_quadro)[:10],
                        "%Y-%m-%d"
                    ).date()
                )
            except Exception:
                continue

        quantidade_aulas_fin_quadro = (
            24
            if "24" in str(plano_fin_quadro)
            else 8
        )

        try:
            data_renovacao_fin_quadro = (
                calcular_data_renovacao(
                    inicio_ciclo_fin_quadro,
                    dias_turma_fin_quadro,
                    quantidade_aulas_fin_quadro,
                    dias_sem_aula_fin_quadro,
                    antecipacoes_realizadas_no_fechamento(registro_fin_quadro[0], dias_sem_aula_fin_quadro)
                )
            )
        except Exception:
            continue

        if not data_renovacao_fin_quadro:
            continue

        diferenca_fin_quadro = (
            data_renovacao_fin_quadro
            - hoje_fin_quadro
        ).days

        if diferenca_fin_quadro < 0:
            alunos_atrasados_quadro.append(
                (
                    registro_fin_quadro[0],
                    nome_fin_quadro,
                    data_renovacao_fin_quadro
                )
            )

        elif 0 <= diferenca_fin_quadro <= 7:
            alunos_a_vencer_quadro.append(
                (
                    registro_fin_quadro[0],
                    nome_fin_quadro,
                    data_renovacao_fin_quadro
                )
            )

    col_fin_1, col_fin_2, col_fin_3 = st.columns(3)

    col_fin_1.metric(
        "💰 Recebido no mês",
        f"R$ {recebido_mes_quadro:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )

    col_fin_2.metric(
        "🟡 A vencer em 7 dias",
        len(alunos_a_vencer_quadro)
    )

    col_fin_3.metric(
        "🔴 Atrasados",
        len(alunos_atrasados_quadro)
    )

    if (
        alunos_a_vencer_quadro
        or alunos_atrasados_quadro
    ):
        col_lista_1, col_lista_2 = st.columns(2)

        with col_lista_1:
            with st.expander(
                "🟡 Ver alunos a vencer",
                expanded=False
            ):
                if not alunos_a_vencer_quadro:
                    st.caption(
                        "Nenhum aluno vence nos próximos 7 dias."
                    )
                else:
                    alunos_a_vencer_quadro.sort(
                        key=lambda item: item[2]
                    )

                    for (
                        aluno_id_vencer,
                        nome_vencer,
                        data_vencer
                    ) in alunos_a_vencer_quadro:
                        col_nome_vencer, col_data_vencer = (
                            st.columns([2, 1])
                        )

                        if col_nome_vencer.button(
                            f"👤 {nome_vencer}",
                            key=(
                                f"historico_fin_vencer_"
                                f"{aluno_id_vencer}"
                            ),
                            use_container_width=True
                        ):
                            abrir_historico_aluno(
                                aluno_id_vencer
                            )

                        col_data_vencer.write(
                            data_vencer.strftime(
                                "%d/%m/%Y"
                            )
                        )

        with col_lista_2:
            with st.expander(
                "🔴 Ver alunos atrasados",
                expanded=False
            ):
                if not alunos_atrasados_quadro:
                    st.caption(
                        "Nenhum aluno atrasado."
                    )
                else:
                    alunos_atrasados_quadro.sort(
                        key=lambda item: item[2],
                        reverse=True
                    )

                    for (
                        aluno_id_atrasado,
                        nome_atrasado,
                        data_atrasada
                    ) in alunos_atrasados_quadro:
                        col_nome_atrasado, col_data_atrasada = (
                            st.columns([2, 1])
                        )

                        if col_nome_atrasado.button(
                            f"👤 {nome_atrasado}",
                            key=(
                                f"historico_fin_atrasado_"
                                f"{aluno_id_atrasado}"
                            ),
                            use_container_width=True
                        ):
                            abrir_historico_aluno(
                                aluno_id_atrasado
                            )

                        col_data_atrasada.write(
                            data_atrasada.strftime(
                                "%d/%m/%Y"
                            )
                        )

    st.divider()

    aba_pagamento, aba_historico, aba_edicao = st.tabs(
        [
            "➕ Novo pagamento",
            "📊 Resumo / Histórico",
            "✏️ Editar / Excluir"
        ]
    )

    # =========================
    # ABA 1 - NOVO PAGAMENTO
    # =========================
    with aba_pagamento:
        st.subheader("Novo pagamento")

        cursor.execute("""
            SELECT id, nome, tabela_preco
            FROM alunos
            ORDER BY nome
        """)

        alunos_financeiro = cursor.fetchall()

        if len(alunos_financeiro) == 0:
            st.info("Nenhum aluno cadastrado.")

        else:
            opcoes_alunos = {
                aluno[1]: {
                    "id": aluno[0],
                    "tabela_preco": aluno[2]
                }
                for aluno in alunos_financeiro
            }

            aluno_escolhido = st.selectbox(
                "Aluno",
                list(opcoes_alunos.keys()),
                key="financeiro_aluno"
            )

            aluno_id_financeiro = (
                opcoes_alunos[
                    aluno_escolhido
                ]["id"]
            )

            tabela_aluno = (
                opcoes_alunos[
                    aluno_escolhido
                ]["tabela_preco"]
            )

            if tabela_aluno not in [
                "Antigo",
                "Novo"
            ]:
                tabela_aluno = "Antigo"

            tabela_escolhida = st.selectbox(
                "Tabela de preço",
                [
                    "Antigo",
                    "Novo"
                ],
                index=(
                    0
                    if tabela_aluno == "Antigo"
                    else 1
                ),
                key=(
                    f"financeiro_tabela_preco_"
                    f"{aluno_id_financeiro}"
                )
            )
            plano = st.selectbox(
                "Plano",
                [
                    "8 aulas",
                    "24 aulas"
                ],
                key="financeiro_plano"
            )

            data_pagamento = st.date_input(
                "Data do pagamento",
                key="financeiro_data"
            )

            data_inicio_ciclo = st.date_input(
                "Início do ciclo",
                key="financeiro_inicio_ciclo"
            )
            # =========================
            # PREVISÃO DE RENOVAÇÃO
            # =========================
            cursor.execute("""
                SELECT turmas.dias
                FROM alunos
                LEFT JOIN turmas
                    ON alunos.turma_id = turmas.id
                WHERE alunos.id = ?
            """, (
                aluno_id_financeiro,
            ))

            resultado_turma = cursor.fetchone()

            if resultado_turma:
                dias_turma_aluno = resultado_turma[0]
            else:
                dias_turma_aluno = None

            dias_fechados = calendario_sem_aula()

            if plano == "8 aulas":
                quantidade_aulas_plano = 8
            else:
                quantidade_aulas_plano = 24

            data_renovacao = calcular_data_renovacao(
                data_inicio_ciclo,
                dias_turma_aluno,
                quantidade_aulas_plano,
                dias_fechados,
                antecipacoes_realizadas_no_fechamento(aluno_id_financeiro, dias_fechados)
            )

            if data_renovacao:
                st.success(
                    f"📅 Renovação prevista: "
                    f"{data_renovacao.strftime('%d/%m/%Y')}"
                )
            else:
                st.warning(
                    "Não foi possível calcular a renovação. "
                    "Confira se o aluno está vinculado a uma turma."
                )
            # =========================
            # VALORES DO PLANO
            # =========================
            data_reajuste = date(2027, 1, 1)

            if data_pagamento >= data_reajuste:
                tabela_usada = "Novo"
            else:
                tabela_usada = tabela_escolhida

            if plano == "8 aulas":
                if tabela_usada == "Antigo":
                    valor = 150.00
                else:
                    valor = 180.00

            else:
                if tabela_usada == "Antigo":
                    valor = 410.00
                else:
                    valor = 500.00

            st.info(
                f"Tabela aplicada: {tabela_usada} | "
                f"Plano: {plano} | "
                f"Valor: R$ {valor:.2f}"
            )

            valor_original = valor
            aplicar_desconto = st.checkbox("Aplicar desconto pontual", key=f"desconto_ativo_{aluno_id_financeiro}_{plano}_{data_inicio_ciclo}_{valor_original}")
            observacao_desconto = ""
            if aplicar_desconto:
                valor = st.number_input("Valor a receber (R$)", min_value=0.0,
                    max_value=float(valor_original), value=float(valor_original), step=0.01,
                    format="%.2f", key=f"desconto_valor_{aluno_id_financeiro}_{plano}_{data_inicio_ciclo}_{valor_original}")
                observacao_desconto = st.text_area("Motivo do desconto (obrigatório)",
                    key=f"desconto_motivo_{aluno_id_financeiro}_{plano}_{data_inicio_ciclo}_{valor_original}").strip()
                st.metric("Desconto concedido", f"R$ {valor_original - valor:.2f}")
                st.caption("Desconto exclusivo deste lançamento. O preço do plano e a quantidade de aulas não serão alterados.")

            forma_pagamento = st.selectbox(
                "Forma de pagamento",
                [
                    "PIX",
                    "Dinheiro",
                    "Débito",
                    "Crédito"
                ],
                key="financeiro_forma"
            )

            if forma_pagamento in [
                "Débito",
                "Crédito"
            ]:
                taxa_percentual = st.number_input(
                    "Taxa do cartão (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=0.0,
                    step=0.1,
                    key="financeiro_taxa"
                )
            else:
                taxa_percentual = 0.0

            valor_taxa = (
                valor
                * taxa_percentual
                / 100
            )

            valor_liquido = (
                valor
                - valor_taxa
            )

            col1, col2 = st.columns(2)

            col1.metric(
                "Valor da taxa",
                f"R$ {valor_taxa:.2f}"
            )

            col2.metric(
                "Valor líquido",
                f"R$ {valor_liquido:.2f}"
            )

            status_pagamento = st.selectbox(
                "Status",
                [
                    "Pago",
                    "Pendente"
                ],
                key="financeiro_status"
            )

            if st.button(
                "Salvar pagamento",
                key="salvar_pagamento",
                disabled=valor < valor_original and not observacao_desconto
            ):
                cursor.execute("""
                    INSERT INTO financeiro
                    (
                        aluno_id,
                        valor,
                        data_pagamento,
                        data_inicio_ciclo,
                        forma_pagamento,
                        status,
                        taxa_percentual,
                        valor_taxa,
                        valor_liquido,
                        plano, valor_original, observacao_desconto
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    aluno_id_financeiro,
                    valor,
                    str(data_pagamento),
                    str(data_inicio_ciclo),
                    forma_pagamento,
                    status_pagamento,
                    taxa_percentual,
                    valor_taxa,
                    valor_liquido,
                    plano, valor_original, observacao_desconto
                ))

                conn.commit()

                st.success(
                    "Pagamento salvo com sucesso!"
                )

    # =========================
    # ABA 2 - RESUMO / HISTÓRICO
    # =========================
    with aba_historico:
        st.subheader("Resumo financeiro")

        cursor.execute("""
            SELECT
                financeiro.id,
                alunos.nome,
                financeiro.valor,
                financeiro.data_pagamento,
                financeiro.data_inicio_ciclo,
                financeiro.forma_pagamento,
                financeiro.status,
                financeiro.valor_taxa,
                financeiro.valor_liquido,
                financeiro.plano, financeiro.valor_original, financeiro.observacao_desconto
            FROM financeiro
            INNER JOIN alunos
                ON financeiro.aluno_id = alunos.id
            ORDER BY financeiro.id DESC
        """)

        pagamentos = cursor.fetchall()

        total_recebido = 0
        total_pendente = 0
        total_taxas = 0
        total_liquido = 0

        for pagamento in pagamentos:
            if pagamento[6] == "Pago":
                total_recebido += pagamento[2]
                total_taxas += pagamento[7] or 0
                total_liquido += pagamento[8] or 0

            else:
                total_pendente += pagamento[2]

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Total bruto",
            f"R$ {total_recebido:.2f}"
        )

        col2.metric(
            "Taxas",
            f"R$ {total_taxas:.2f}"
        )

        col3.metric(
            "Total líquido",
            f"R$ {total_liquido:.2f}"
        )

        col4.metric(
            "Pendente",
            f"R$ {total_pendente:.2f}"
        )

        st.divider()
        st.subheader("Histórico")

        if len(pagamentos) == 0:
            st.info(
                "Nenhum pagamento registrado ainda."
            )

        else:
            for pagamento in pagamentos:
                plano_historico = (
                    pagamento[9]
                    or "Não informado"
                )

                inicio_ciclo_historico = (
                    pagamento[4]
                    or pagamento[3]
                )

                st.write(
                    f"**{pagamento[1]}** | "
                    f"Plano: {plano_historico} | "
                    f"Bruto: R$ {pagamento[2]:.2f} | "
                    f"Taxa: R$ {(pagamento[7] or 0):.2f} | "
                    f"Líquido: R$ {(pagamento[8] or 0):.2f} | "
                    f"Pagamento: {pagamento[3]} | "
                    f"Início do ciclo: {inicio_ciclo_historico} | "
                    f"{pagamento[5]} | "
                    f"{pagamento[6]}"
                )
                if pagamento[10] is not None and pagamento[10] > pagamento[2]:
                    st.caption(f"Valor original: R$ {pagamento[10]:.2f} | Desconto: R$ {float(pagamento[10])-float(pagamento[2]):.2f}")
                if pagamento[11]:
                    st.text(f"Observação: {pagamento[11]}")

    # =========================
    # ABA 3 - EDITAR / EXCLUIR
    # =========================
    with aba_edicao:
        st.subheader(
            "Editar ou excluir lançamento"
        )

        cursor.execute("""
            SELECT
                financeiro.id,
                alunos.nome,
                financeiro.valor,
                financeiro.data_pagamento,
                financeiro.data_inicio_ciclo,
                financeiro.forma_pagamento,
                financeiro.status,
                financeiro.taxa_percentual,
                financeiro.valor_taxa,
                financeiro.valor_liquido,
                financeiro.plano
            FROM financeiro
            INNER JOIN alunos
                ON financeiro.aluno_id = alunos.id
            ORDER BY financeiro.id DESC
        """)

        lancamentos = cursor.fetchall()

        if len(lancamentos) == 0:
            st.info(
                "Nenhum lançamento disponível para edição."
            )

        else:
            opcoes_lancamentos = {
                (
                    f"ID {l[0]} - "
                    f"{l[1]} - "
                    f"R$ {l[2]:.2f}"
                ): l[0]
                for l in lancamentos
            }

            lancamento_escolhido = st.selectbox(
                "Selecione o lançamento",
                list(opcoes_lancamentos.keys()),
                key="editar_financeiro"
            )

            lancamento_id = opcoes_lancamentos[
                lancamento_escolhido
            ]

            cursor.execute("""
                SELECT
                    valor,
                    data_pagamento,
                    data_inicio_ciclo,
                    forma_pagamento,
                    status,
                    taxa_percentual,
                    plano, valor_original, observacao_desconto
                FROM financeiro
                WHERE id = ?
            """, (
                lancamento_id,
            ))

            dados_financeiro = cursor.fetchone()

            novo_valor = st.number_input(
                "Valor bruto",
                min_value=0.0,
                value=float(
                    dados_financeiro[0] or 0
                ),
                key=(
                    f"editar_valor_financeiro_"
                    f"{lancamento_id}"
                )
            )

            original_edicao = float(dados_financeiro[7]) if dados_financeiro[7] is not None else float(dados_financeiro[0] or 0)
            st.caption(f"Valor de referência do lançamento: R$ {original_edicao:.2f}")
            motivo_edicao = st.text_area("Observação / motivo do desconto", value=dados_financeiro[8] or "", key=f"editar_desconto_motivo_{lancamento_id}").strip()
            if novo_valor < original_edicao and not motivo_edicao:
                st.warning("Informe o motivo do desconto para salvar.")
            # =========================
            # DATAS
            # =========================
            if dados_financeiro[1]:
                data_pagamento_atual = (
                    datetime.strptime(
                        dados_financeiro[1],
                        "%Y-%m-%d"
                    ).date()
                )
            else:
                data_pagamento_atual = date.today()

            if dados_financeiro[2]:
                data_inicio_ciclo_atual = (
                    datetime.strptime(
                        dados_financeiro[2],
                        "%Y-%m-%d"
                    ).date()
                )
            else:
                data_inicio_ciclo_atual = (
                    data_pagamento_atual
                )

            nova_data_pagamento = st.date_input(
                "Data do pagamento",
                value=data_pagamento_atual,
                key=(
                    f"editar_data_pagamento_"
                    f"{lancamento_id}"
                )
            )

            nova_data_inicio_ciclo = st.date_input(
                "Início do ciclo",
                value=data_inicio_ciclo_atual,
                key=(
                    f"editar_inicio_ciclo_"
                    f"{lancamento_id}"
                )
            )

            planos_edicao = [
                "8 aulas",
                "24 aulas"
            ]

            plano_atual = dados_financeiro[6]

            if plano_atual in planos_edicao:
                indice_plano = planos_edicao.index(
                    plano_atual
                )
            else:
                indice_plano = 0

            novo_plano = st.selectbox(
                "Plano",
                planos_edicao,
                index=indice_plano,
                key=(
                    f"editar_plano_financeiro_"
                    f"{lancamento_id}"
                )
            )

            formas_pagamento = [
                "PIX",
                "Dinheiro",
                "Débito",
                "Crédito"
            ]

            forma_atual = dados_financeiro[3]

            if forma_atual in formas_pagamento:
                indice_forma = formas_pagamento.index(
                    forma_atual
                )
            else:
                indice_forma = 0

            nova_forma = st.selectbox(
                "Forma de pagamento",
                formas_pagamento,
                index=indice_forma,
                key=(
                    f"editar_forma_financeiro_"
                    f"{lancamento_id}"
                )
            )

            status_opcoes = [
                "Pago",
                "Pendente"
            ]

            status_atual = dados_financeiro[4]

            if status_atual in status_opcoes:
                indice_status = status_opcoes.index(
                    status_atual
                )
            else:
                indice_status = 0

            novo_status = st.selectbox(
                "Status",
                status_opcoes,
                index=indice_status,
                key=(
                    f"editar_status_financeiro_"
                    f"{lancamento_id}"
                )
            )

            if nova_forma in [
                "Débito",
                "Crédito"
            ]:
                nova_taxa = st.number_input(
                    "Taxa do cartão (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=float(
                        dados_financeiro[5] or 0
                    ),
                    key=(
                        f"editar_taxa_financeiro_"
                        f"{lancamento_id}"
                    )
                )

            else:
                nova_taxa = 0.0

            novo_valor_taxa = (
                novo_valor
                * nova_taxa
                / 100
            )

            novo_valor_liquido = (
                novo_valor
                - novo_valor_taxa
            )

            col1, col2 = st.columns(2)

            col1.metric(
                "Taxa",
                f"R$ {novo_valor_taxa:.2f}"
            )

            col2.metric(
                "Líquido",
                f"R$ {novo_valor_liquido:.2f}"
            )

            col_salvar, col_excluir = st.columns(2)

            if col_salvar.button(
                "Salvar alterações",
                key=(
                    f"salvar_financeiro_"
                    f"{lancamento_id}"
                ), disabled=novo_valor < original_edicao and not motivo_edicao
            ):
                cursor.execute("""
                    UPDATE financeiro
                    SET
                        valor = ?,
                        data_pagamento = ?,
                        data_inicio_ciclo = ?,
                        forma_pagamento = ?,
                        status = ?,
                        taxa_percentual = ?,
                        valor_taxa = ?,
                        valor_liquido = ?,
                        plano = ?, valor_original = ?, observacao_desconto = ?
                    WHERE id = ?
                """, (
                    novo_valor,
                    str(nova_data_pagamento),
                    str(nova_data_inicio_ciclo),
                    nova_forma,
                    novo_status,
                    nova_taxa,
                    novo_valor_taxa,
                    novo_valor_liquido,
                    novo_plano, original_edicao, motivo_edicao,
                    lancamento_id
                ))

                conn.commit()

                st.success(
                    "Lançamento atualizado com sucesso!"
                )

            if col_excluir.button(
                "Excluir lançamento",
                key=(
                    f"excluir_financeiro_"
                    f"{lancamento_id}"
                )
            ):
                cursor.execute(
                    """
                    DELETE FROM financeiro
                    WHERE id = ?
                    """,
                    (
                        lancamento_id,
                    )
                )

                conn.commit()

                st.success(
                    "Lançamento excluído com sucesso!"
                )

                st.rerun()
elif menu == "🩺 Fisioterapia":
    st.title("Fisioterapia")

    aba_atendimento, aba_resumo, aba_edicao = st.tabs(
        [
            "➕ Novo atendimento",
            "📊 Resumo",
            "✏️ Editar / Excluir"
        ]
    )

    # =========================
    # ABA 1 - NOVO ATENDIMENTO
    # =========================
    with aba_atendimento:
        st.subheader("Novo atendimento")

        if "fisio_form_version" not in st.session_state:
            st.session_state.fisio_form_version = 0

        versao_fisio = st.session_state.fisio_form_version

        if st.session_state.pop(
            "fisio_atendimento_salvo",
            False
        ):
            st.success(
                "Atendimento salvo com sucesso!"
            )

        paciente = st.text_input(
            "Nome do paciente",
            key=f"fisio_paciente_{versao_fisio}"
        )

        data_atendimento = st.date_input(
            "Data do atendimento",
            key=f"fisio_data_{versao_fisio}"
        )

        valor_fisio = st.number_input(
            "Valor do atendimento",
            min_value=0.0,
            value=80.0,
            step=10.0,
            key=f"fisio_valor_{versao_fisio}"
        )

        forma_pagamento_fisio = st.selectbox(
            "Forma de pagamento",
            [
                "PIX",
                "Dinheiro",
                "Débito",
                "Crédito"
            ],
            key=f"fisio_pagamento_{versao_fisio}"
        )

        if forma_pagamento_fisio in [
            "Débito",
            "Crédito"
        ]:
            taxa_fisio = st.number_input(
                "Taxa do cartão (%)",
                min_value=0.0,
                max_value=100.0,
                value=0.0,
                step=0.1,
                key=f"fisio_taxa_{versao_fisio}"
            )

        else:
            taxa_fisio = 0.0

        valor_taxa_fisio = (
            valor_fisio
            * taxa_fisio
            / 100
        )

        valor_liquido_fisio = (
            valor_fisio
            - valor_taxa_fisio
        )

        col1, col2 = st.columns(2)

        col1.metric(
            "Valor da taxa",
            f"R$ {valor_taxa_fisio:.2f}"
        )

        col2.metric(
            "Valor líquido",
            f"R$ {valor_liquido_fisio:.2f}"
        )

        profissional = st.text_input(
            "Profissional",
            value="Igor",
            key=f"fisio_profissional_{versao_fisio}"
        )

        observacao_fisio = st.text_area(
            "Observação",
            key=f"fisio_observacao_{versao_fisio}"
        )

        if st.button(
            "Salvar atendimento",
            key=(
                f"salvar_atendimento_fisio_"
                f"{versao_fisio}"
            )
        ):
            if paciente.strip() == "":
                st.warning(
                    "Digite o nome do paciente."
                )

            else:
                cursor.execute("""
                    INSERT INTO fisioterapia
                    (
                        paciente,
                        data,
                        valor,
                        forma_pagamento,
                        taxa_percentual,
                        valor_taxa,
                        valor_liquido,
                        profissional,
                        observacao
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    paciente,
                    str(data_atendimento),
                    valor_fisio,
                    forma_pagamento_fisio,
                    taxa_fisio,
                    valor_taxa_fisio,
                    valor_liquido_fisio,
                    profissional,
                    observacao_fisio
                ))

                conn.commit()

                st.session_state[
                    "fisio_atendimento_salvo"
                ] = True

                st.session_state.fisio_form_version += 1

                st.rerun()  
    # =========================
    # ABA 3 - EDITAR / EXCLUIR
    # =========================
    with aba_edicao:
        st.subheader(
            "Editar ou excluir atendimento"
        )

        cursor.execute("""
            SELECT
                id,
                paciente,
                data,
                valor,
                forma_pagamento,
                taxa_percentual,
                valor_taxa,
                valor_liquido,
                profissional,
                observacao
            FROM fisioterapia
            ORDER BY id DESC
        """)

        atendimentos_edicao = cursor.fetchall()

        if len(atendimentos_edicao) == 0:
            st.info(
                "Nenhum atendimento disponível para edição."
            )

        else:
            opcoes_atendimentos = {
                f"ID {a[0]} - {a[1]} - R$ {a[3]:.2f}": a[0]
                for a in atendimentos_edicao
            }

            atendimento_selecionado = st.selectbox(
                "Selecione o atendimento",
                list(opcoes_atendimentos.keys()),
                key="editar_fisio"
            )

            atendimento_id = opcoes_atendimentos[
                atendimento_selecionado
            ]

            cursor.execute("""
                SELECT
                    paciente,
                    valor,
                    forma_pagamento,
                    taxa_percentual,
                    profissional,
                    observacao
                FROM fisioterapia
                WHERE id = ?
            """, (
                atendimento_id,
            ))

            dados_atendimento = cursor.fetchone()

            novo_paciente = st.text_input(
                "Paciente",
                value=dados_atendimento[0] or "",
                key=f"editar_paciente_fisio_{atendimento_id}"
            )

            novo_valor_fisio = st.number_input(
                "Valor do atendimento",
                min_value=0.0,
                value=float(
                    dados_atendimento[1] or 0
                ),
               key=f"editar_valor_fisio_{atendimento_id}"
            )

            formas_fisio = [
                "PIX",
                "Dinheiro",
                "Débito",
                "Crédito"
            ]

            forma_atual_fisio = dados_atendimento[2]

            if forma_atual_fisio in formas_fisio:
                indice_forma_fisio = formas_fisio.index(
                    forma_atual_fisio
                )
            else:
                indice_forma_fisio = 0

            nova_forma_fisio = st.selectbox(
                "Forma de pagamento",
                formas_fisio,
                index=indice_forma_fisio,
                key=f"editar_forma_fisio_{atendimento_id}"
            )

            if nova_forma_fisio in ["Débito", "Crédito"]:
                nova_taxa_fisio = st.number_input(
                    "Taxa do cartão (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=float(
                        dados_atendimento[3] or 0
                    ),
                    key=f"editar_taxa_fisio_{atendimento_id}"
                )
            else:
                nova_taxa_fisio = 0.0

            novo_valor_taxa_fisio = (
                novo_valor_fisio
                * nova_taxa_fisio
                / 100
            )

            novo_liquido_fisio = (
                novo_valor_fisio
                - novo_valor_taxa_fisio
            )

            novo_profissional = st.text_input(
                "Profissional",
                value=dados_atendimento[4] or "",
                key=f"editar_profissional_fisio_{atendimento_id}"
            )

            nova_observacao_fisio = st.text_area(
                "Observação",
                value=dados_atendimento[5] or "",
                key=f"editar_observacao_fisio_{atendimento_id}"
            )

            col1, col2 = st.columns(2)

            col1.metric(
                "Valor da taxa",
                f"R$ {novo_valor_taxa_fisio:.2f}"
            )

            col2.metric(
                "Valor líquido",
                f"R$ {novo_liquido_fisio:.2f}"
            )

            col_salvar, col_excluir = st.columns(2)

            if col_salvar.button(
                "Salvar alterações",
                key=f"salvar_edicao_fisio_{atendimento_id}"
            ):
                cursor.execute("""
                    UPDATE fisioterapia
                    SET
                        paciente = ?,
                        valor = ?,
                        forma_pagamento = ?,
                        taxa_percentual = ?,
                        valor_taxa = ?,
                        valor_liquido = ?,
                        profissional = ?,
                        observacao = ?
                    WHERE id = ?
                """, (
                    novo_paciente,
                    novo_valor_fisio,
                    nova_forma_fisio,
                    nova_taxa_fisio,
                    novo_valor_taxa_fisio,
                    novo_liquido_fisio,
                    novo_profissional,
                    nova_observacao_fisio,
                    atendimento_id
                ))

                conn.commit()

                st.success(
                    "Atendimento atualizado com sucesso!"
                )

            if col_excluir.button(
                "Excluir atendimento",
                key=f"excluir_fisio_{atendimento_id}"
            ):
                cursor.execute(
                    "DELETE FROM fisioterapia WHERE id = ?",
                    (
                        atendimento_id,
                    )
                )

                conn.commit()

                st.success(
                    "Atendimento excluído com sucesso!"
                )
elif menu == "💸 Despesas":
    st.title("Despesas")

    aba_nova, aba_historico, aba_edicao = st.tabs(
        [
            "➕ Nova despesa",
            "📋 Histórico / Resumo",
            "✏️ Editar / Excluir"
        ]
    )

    # =========================
    # ABA 1 - NOVA DESPESA
    # =========================
    with aba_nova:
        st.subheader("Nova despesa")

        descricao = st.text_input(
            "Descrição da despesa",
            key="despesa_descricao"
        )

        categoria = st.selectbox(
            "Categoria",
            [
                "Aluguel",
                "Energia",
                "Internet",
                "Água",
                "Material de limpeza",
                "Materiais",
                "Salários",
                "Manutenção",
                "Impostos",
                "Outros"
            ],
            key="despesa_categoria"
        )

        valor_despesa = st.number_input(
            "Valor da despesa",
            min_value=0.0,
            value=0.0,
            step=10.0,
            key="despesa_valor"
        )

        data_despesa = st.date_input(
            "Data da despesa",
            key="despesa_data"
        )

        forma_pagamento_despesa = st.selectbox(
            "Forma de pagamento",
            [
                "PIX",
                "Dinheiro",
                "Débito",
                "Crédito",
                "Boleto",
                "Transferência"
            ],
            key="despesa_pagamento"
        )

        observacao = st.text_area(
            "Observação",
            key="despesa_observacao"
        )

        if st.button(
            "Salvar despesa",
            key="salvar_despesa"
        ):
            if descricao.strip() == "":
                st.warning(
                    "Digite a descrição da despesa."
                )

            elif valor_despesa <= 0:
                st.warning(
                    "Informe um valor maior que zero."
                )

            else:
                cursor.execute("""
                    INSERT INTO despesas
                    (
                        descricao,
                        categoria,
                        valor,
                        data,
                        forma_pagamento,
                        observacao
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    descricao,
                    categoria,
                    valor_despesa,
                    str(data_despesa),
                    forma_pagamento_despesa,
                    observacao
                ))

                conn.commit()

                st.success(
                    "Despesa salva com sucesso!"
                )

    # =========================
    # ABA 2 - HISTÓRICO / RESUMO
    # =========================
    with aba_historico:
        st.subheader("Resumo das despesas")

        cursor.execute("""
            SELECT
                id,
                descricao,
                categoria,
                valor,
                data,
                forma_pagamento,
                observacao
            FROM despesas
            ORDER BY id DESC
        """)

        despesas = cursor.fetchall()

        total_despesas = 0

        for despesa in despesas:
            total_despesas += despesa[3]

        st.metric(
            "Total de despesas",
            f"R$ {total_despesas:.2f}"
        )

        st.divider()
        st.subheader("Histórico")

        if len(despesas) == 0:
            st.info(
                "Nenhuma despesa registrada ainda."
            )

        else:
            for despesa in despesas:
                st.write(
                    f"**{despesa[1]}** | "
                    f"{despesa[2]} | "
                    f"R$ {despesa[3]:.2f} | "
                    f"{despesa[4]} | "
                    f"{despesa[5]}"
                )

                if despesa[6]:
                    st.caption(
                        f"Observação: {despesa[6]}"
                    )

    # =========================
    # ABA 3 - EDITAR / EXCLUIR
    # =========================
    with aba_edicao:
        st.subheader(
            "Editar ou excluir despesa"
        )

        cursor.execute("""
            SELECT
                id,
                descricao,
                categoria,
                valor,
                data,
                forma_pagamento,
                observacao
            FROM despesas
            ORDER BY id DESC
        """)

        despesas_edicao = cursor.fetchall()

        if len(despesas_edicao) == 0:
            st.info(
                "Nenhuma despesa disponível para edição."
            )

        else:
            opcoes_despesas = {
                f"ID {d[0]} - {d[1]} - R$ {d[3]:.2f}": d[0]
                for d in despesas_edicao
            }

            despesa_selecionada = st.selectbox(
                "Selecione a despesa",
                list(opcoes_despesas.keys()),
                key="editar_despesa"
            )

            despesa_id = opcoes_despesas[
                despesa_selecionada
            ]

            cursor.execute("""
                SELECT
                    descricao,
                    categoria,
                    valor,
                    forma_pagamento,
                    observacao
                FROM despesas
                WHERE id = ?
            """, (
                despesa_id,
            ))

            dados_despesa = cursor.fetchone()

            nova_descricao = st.text_input(
                "Descrição",
                value=dados_despesa[0] or "",
                key="editar_descricao_despesa"
            )

            categorias = [
                "Aluguel",
                "Energia",
                "Internet",
                "Água",
                "Material de limpeza",
                "Materiais",
                "Salários",
                "Manutenção",
                "Impostos",
                "Outros"
            ]

            categoria_atual = dados_despesa[1]

            if categoria_atual in categorias:
                indice_categoria = categorias.index(
                    categoria_atual
                )
            else:
                indice_categoria = 0

            nova_categoria = st.selectbox(
                "Categoria",
                categorias,
                index=indice_categoria,
                key="editar_categoria_despesa"
            )

            novo_valor_despesa = st.number_input(
                "Valor",
                min_value=0.0,
                value=float(
                    dados_despesa[2] or 0
                ),
                key="editar_valor_despesa"
            )

            formas_despesa = [
                "PIX",
                "Dinheiro",
                "Débito",
                "Crédito",
                "Boleto",
                "Transferência"
            ]

            forma_atual_despesa = dados_despesa[3]

            if forma_atual_despesa in formas_despesa:
                indice_forma = formas_despesa.index(
                    forma_atual_despesa
                )
            else:
                indice_forma = 0

            nova_forma_despesa = st.selectbox(
                "Forma de pagamento",
                formas_despesa,
                index=indice_forma,
                key="editar_forma_despesa"
            )

            nova_observacao = st.text_area(
                "Observação",
                value=dados_despesa[4] or "",
                key="editar_observacao_despesa"
            )

            col_salvar, col_excluir = st.columns(2)

            if col_salvar.button(
                "Salvar alterações",
                key="salvar_edicao_despesa"
            ):
                cursor.execute("""
                    UPDATE despesas
                    SET
                        descricao = ?,
                        categoria = ?,
                        valor = ?,
                        forma_pagamento = ?,
                        observacao = ?
                    WHERE id = ?
                """, (
                    nova_descricao,
                    nova_categoria,
                    novo_valor_despesa,
                    nova_forma_despesa,
                    nova_observacao,
                    despesa_id
                ))

                conn.commit()

                st.success(
                    "Despesa atualizada com sucesso!"
                )

            if col_excluir.button(
                "Excluir despesa",
                key="excluir_despesa"
            ):
                cursor.execute(
                    "DELETE FROM despesas WHERE id = ?",
                    (
                        despesa_id,
                    )
                )

                conn.commit()

                st.success(
                    "Despesa excluída com sucesso!"
                )

elif menu == "👨‍🏫 Instrutores":
    st.title("Instrutores")

    aba_cadastro, aba_lista, aba_pagamentos = st.tabs(
        [
            "➕ Cadastrar",
            "👨‍🏫 Instrutores cadastrados",
            "💰 Pagamentos"
        ]
    )

    # =========================
    # ABA 1 - CADASTRAR
    # =========================
    with aba_cadastro:
        st.subheader("Cadastrar instrutor")

        nome_instrutor = st.text_input(
            "Nome do instrutor",
            key="instrutor_nome"
        )

        profissao_instrutor = st.text_input(
            "Profissão",
            key="instrutor_profissao"
        )

        percentual_instrutor = st.number_input(
            "Percentual de pagamento (%)",
            min_value=0.0,
            max_value=100.0,
            value=50.0,
            step=1.0,
            key="instrutor_percentual"
        )

        observacao_instrutor = st.text_area(
            "Observação",
            key="instrutor_observacao"
        )

        if st.button(
            "Cadastrar instrutor",
            key="salvar_instrutor"
        ):
            if nome_instrutor.strip() == "":
                st.warning(
                    "Digite o nome do instrutor."
                )

            else:
                cursor.execute("""
                    INSERT INTO instrutores
                    (
                        nome,
                        profissao,
                        percentual,
                        observacao
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    nome_instrutor,
                    profissao_instrutor,
                    percentual_instrutor,
                    observacao_instrutor
                ))

                conn.commit()

                st.success(
                    "Instrutor cadastrado com sucesso!"
                )

    # =========================
    # ABA 2 - INSTRUTORES CADASTRADOS
    # =========================
    with aba_lista:
        st.subheader("Instrutores cadastrados")

        cursor.execute("""
            SELECT
                id,
                nome,
                profissao,
                percentual,
                observacao
            FROM instrutores
            ORDER BY nome
        """)

        instrutores = cursor.fetchall()

        if len(instrutores) == 0:
            st.info(
                "Nenhum instrutor cadastrado."
            )

        else:
            for instrutor in instrutores:
                st.write(
                    f"**{instrutor[1]}** | "
                    f"{instrutor[2]} | "
                    f"Pagamento: {instrutor[3]:.0f}%"
                )

                if instrutor[4]:
                    st.caption(
                        f"Observação: {instrutor[4]}"
                    )

    # =========================
    # ABA 3 - PAGAMENTOS
    # =========================
    with aba_pagamentos:
        st.subheader("Pagamento dos Instrutores")

        data_inicio = st.date_input(
            "Data inicial",
            key="instrutor_data_inicio"
        )

        data_fim = st.date_input(
            "Data final",
            key="instrutor_data_fim"
        )

        valor_aula_aluno = st.number_input(
            "Valor da aula por aluno",
            min_value=0.0,
            value=18.75,
            step=0.50,
            key="instrutor_valor_aula"
        )

        cursor.execute("""
            SELECT
                id,
                nome,
                percentual
            FROM instrutores
            ORDER BY nome
        """)

        instrutores_pagamento = cursor.fetchall()

        if len(instrutores_pagamento) == 0:
            st.info(
                "Nenhum instrutor cadastrado."
            )

        else:
            total_geral_instrutores = 0

            for instrutor in instrutores_pagamento:

                instrutor_id = instrutor[0]
                nome = instrutor[1]
                percentual = instrutor[2] or 0

                # =========================
                # AULAS QUE GERAM PAGAMENTO
                # =========================
                cursor.execute("""
                    SELECT
                        p.id,
                        p.data,
                        a.nome,
                        p.status,
                        t.dias,
                        t.horario
                    FROM presencas p

                    INNER JOIN alunos a
                        ON p.aluno_id = a.id

                    INNER JOIN turmas t
                        ON p.turma_id = t.id

                    WHERE p.instrutor_aula = ?

                    AND p.data BETWEEN ? AND ?

                    AND p.status IN (
                        'Presente',
                        'Falta',
                        'Reposição',
                        'Antecipação'
                    )

                    ORDER BY
                        p.data,
                        t.horario,
                        a.nome
                """, (
                    nome,
                    str(data_inicio),
                    str(data_fim)
                ))

                aulas_pagamento = cursor.fetchall()

                quantidade_aulas = len(
                    aulas_pagamento
                )

                nome_normalizado_pagamento = (
                    unicodedata.normalize(
                        "NFKD",
                        str(nome)
                    )
                    .encode("ASCII", "ignore")
                    .decode()
                    .lower()
                    .strip()
                )

                if nome_normalizado_pagamento in (
                    "jose mario",
                    "jose mario "
                ):
                    # Regra específica do José Mário:
                    # R$ 9,38 por aluno em Presença/Falta/aula realizada.
                    valor_por_presenca = 9.38
                else:
                    valor_por_presenca = (
                        valor_aula_aluno
                        * float(percentual)
                        / 100
                    )

                total_instrutor = (
                    quantidade_aulas
                    * valor_por_presenca
                )

                total_geral_instrutores += (
                    total_instrutor
                )

                st.divider()

                st.markdown(
                    f"### 👨‍🏫 {nome}"
                )

                col1, col2, col3 = st.columns(3)

                col1.metric(
                    "Aulas para pagamento",
                    quantidade_aulas
                )

                col2.metric(
                    "Valor por aluno/aula",
                    f"R$ {valor_por_presenca:.2f}"
                )

                col3.metric(
                    "Total a pagar",
                    f"R$ {total_instrutor:.2f}"
                )

                # =========================
                # DETALHAMENTO
                # =========================
                st.markdown(
                    "#### 📋 Detalhamento"
                )

                if len(aulas_pagamento) == 0:
                    st.caption(
                        "Nenhuma aula para pagamento "
                        "nesse período."
                    )

                else:
                    for aula in aulas_pagamento:

                        data_aula = str(
                            aula[1]
                        )

                        try:
                            data_formatada = (
                                datetime.strptime(
                                    data_aula,
                                    "%Y-%m-%d"
                                ).strftime(
                                    "%d/%m/%Y"
                                )
                            )
                        except Exception:
                            data_formatada = data_aula

                        aluno_nome = aula[2]
                        status = aula[3]
                        dias = aula[4]
                        horario = aula[5]

                        # Nome mais claro
                        # para falta remunerada
                        if status == "Falta":
                            status_exibicao = (
                                "Falta (remunerada)"
                            )
                        else:
                            status_exibicao = status

                        st.write(
                            f"**{data_formatada}** | "
                            f"**{aluno_nome}** | "
                            f"{status_exibicao} | "
                            f"{dias} - {horario}"
                        )

            st.divider()

            st.metric(
                "Total geral dos instrutores",
                f"R$ {total_geral_instrutores:.2f}"
            )
elif menu == "📆 Dias sem aula":
    st.title("Dias sem aula")
    if st.session_state.get("mensagem_calendario"):
        st.success(st.session_state.pop("mensagem_calendario"))
    st.caption("As aulas não realizadas durante o fechamento são adiadas. Antecipações já realizadas permanecem válidas no plano do aluno. As renovações são recalculadas automaticamente.")

    aba_cadastrar, aba_lista = st.tabs(["➕ Cadastrar", "📋 Dias e períodos cadastrados"])
    hoje_cal = datetime.now(ZoneInfo("America/Bahia")).date()

    with aba_cadastrar:
        tipo_fechamento = st.radio("Tipo de cadastro", ["Período sem aulas", "Dia avulso"], horizontal=True, key="tipo_fechamento_cal")
        em_periodo = tipo_fechamento == "Período sem aulas"
        if em_periodo:
            col_ini, col_fim = st.columns(2)
            inicio = col_ini.date_input("Primeiro dia sem aula", value=hoje_cal + timedelta(days=1), key="periodo_inicio")
            fim = col_fim.date_input("Último dia sem aula", value=hoje_cal + timedelta(days=22), key="periodo_fim")
            if fim >= inicio:
                st.caption(f"{(fim - inicio).days + 1} dias corridos bloqueados • retorno a partir de {(fim + timedelta(days=1)):%d/%m/%Y}, conforme os dias da turma.")
            else:
                st.warning("A data final deve ser igual ou posterior à inicial.")
        else:
            inicio = st.date_input("Dia sem aula", value=hoje_cal, key="avulso_data")
            fim = inicio
        motivo = st.text_input("Motivo", value="Recesso de fim de ano" if em_periodo else "", key=f"motivo_cal_{em_periodo}")
        observacao = st.text_area("Observação (opcional)", key=f"obs_cal_{em_periodo}")
        if st.button("Cadastrar período completo" if em_periodo else "Salvar dia sem aula", type="primary", use_container_width=True, key="salvar_fechamento"):
            if validar_fechamento(inicio, fim, motivo, avulso=not em_periodo):
                if em_periodo:
                    cursor.execute("""INSERT INTO periodos_sem_aula (data_inicio, data_fim, motivo, observacao)
                        VALUES (?, ?, ?, ?) ON CONFLICT (data_inicio, data_fim) DO NOTHING""",
                        (str(inicio), str(fim), motivo.strip(), observacao.strip()))
                else:
                    cursor.execute("INSERT INTO dias_sem_aula (data, motivo, observacao) VALUES (?, ?, ?)",
                        (str(inicio), motivo.strip(), observacao.strip()))
                st.session_state["mensagem_calendario"] = "Fechamento cadastrado. As datas de renovação já consideram o novo calendário."
                st.rerun()

    with aba_lista:
        st.subheader("Períodos sem aulas")
        cursor.execute("SELECT id, data_inicio, data_fim, motivo, observacao FROM periodos_sem_aula ORDER BY data_inicio DESC")
        periodos = cursor.fetchall()
        if not periodos:
            st.caption("Nenhum período cadastrado.")
        for pid, ini, fim, motivo_p, obs_p in periodos:
            ini, fim = converter_data_calendario(ini), converter_data_calendario(fim)
            with st.expander(f"{ini:%d/%m/%Y} a {fim:%d/%m/%Y} · {motivo_p} · {(fim-ini).days+1} dias"):
                st.caption(f"Retorno previsto a partir de {fim + timedelta(days=1):%d/%m/%Y}, conforme a turma.")
                with st.form(f"editar_periodo_{pid}"):
                    c1, c2 = st.columns(2)
                    nova_ini = c1.date_input("Primeiro dia sem aula", value=ini)
                    nova_fim = c2.date_input("Último dia sem aula", value=fim)
                    novo_motivo = st.text_input("Motivo", value=motivo_p)
                    nova_obs = st.text_area("Observação", value=obs_p or "")
                    confirmar_exclusao = st.checkbox("Confirmo que desejo excluir este período completo")
                    c_salvar, c_excluir = st.columns(2)
                    salvar = c_salvar.form_submit_button("Salvar alterações", use_container_width=True)
                    excluir = c_excluir.form_submit_button("Excluir período", use_container_width=True)
                if salvar and validar_fechamento(nova_ini, nova_fim, novo_motivo, periodo_id=pid):
                    cursor.execute("""UPDATE periodos_sem_aula SET data_inicio=?, data_fim=?, motivo=?, observacao=? WHERE id=?""",
                        (str(nova_ini), str(nova_fim), novo_motivo.strip(), nova_obs.strip(), pid))
                    st.session_state["mensagem_calendario"] = "Período atualizado. As renovações foram recalculadas."
                    st.rerun()
                if excluir:
                    if not confirmar_exclusao:
                        st.warning("Marque a confirmação para excluir o período.")
                    else:
                        cursor.execute("DELETE FROM periodos_sem_aula WHERE id=?", (pid,))
                        st.session_state["mensagem_calendario"] = "Período excluído. Os dias avulsos e feriados cadastrados separadamente foram preservados."
                        st.rerun()

        st.divider()
        st.subheader("Dias avulsos")
        cursor.execute("SELECT id, data, motivo, observacao FROM dias_sem_aula ORDER BY data DESC")
        dias = cursor.fetchall()
        if not dias:
            st.caption("Nenhum dia avulso cadastrado.")
        for did, dia, motivo_d, obs_d in dias:
            st.write(f"📅 {converter_data_calendario(dia):%d/%m/%Y} | {motivo_d or 'Sem motivo informado'}")
            if obs_d:
                st.caption(obs_d)
            if st.button("🗑️ Excluir dia", key=f"excluir_dia_{did}"):
                cursor.execute("DELETE FROM dias_sem_aula WHERE id=?", (did,))
                st.session_state["mensagem_calendario"] = "Dia avulso excluído. Se estiver dentro de um período de recesso, continuará bloqueado."
                st.rerun()
            st.divider()

elif menu == "📊 Relatórios":
    st.title("Relatórios")

    # =========================
    # PERÍODO DO RELATÓRIO
    # =========================
    hoje_relatorio = date.today()

    primeiro_dia_mes = hoje_relatorio.replace(
        day=1
    )

    st.markdown("### 📅 Período")

    usar_periodo_personalizado = st.checkbox(
        "Escolher período personalizado",
        value=False,
        key="relatorio_periodo_personalizado"
    )

    if usar_periodo_personalizado:
        col_data_inicio, col_data_fim = st.columns(2)

        with col_data_inicio:
            data_inicio_relatorio = st.date_input(
                "Data inicial",
                value=primeiro_dia_mes,
                key="relatorio_data_inicio"
            )

        with col_data_fim:
            data_fim_relatorio = st.date_input(
                "Data final",
                value=hoje_relatorio,
                key="relatorio_data_fim"
            )

        if data_inicio_relatorio > data_fim_relatorio:
            st.error(
                "A data inicial não pode ser maior "
                "que a data final."
            )
            st.stop()

        data_inicio_relatorio_sql = str(
            data_inicio_relatorio
        )

        data_fim_relatorio_sql = str(
            data_fim_relatorio
        )

        st.caption(
            f"Período selecionado: "
            f"{data_inicio_relatorio.strftime('%d/%m/%Y')} "
            f"até "
            f"{data_fim_relatorio.strftime('%d/%m/%Y')}"
        )

    else:
        data_inicio_relatorio = primeiro_dia_mes
        data_fim_relatorio = hoje_relatorio

        data_inicio_relatorio_sql = str(
            primeiro_dia_mes
        )

        data_fim_relatorio_sql = str(
            hoje_relatorio
        )

        st.caption(
            f"Resumo do mês atual: "
            f"{primeiro_dia_mes.strftime('%d/%m/%Y')} "
            f"até "
            f"{hoje_relatorio.strftime('%d/%m/%Y')}"
        )

    st.divider()

    from datetime import date
    import calendar

    hoje = date.today()

    meses = [
        "Janeiro",
        "Fevereiro",
        "Março",
        "Abril",
        "Maio",
        "Junho",
        "Julho",
        "Agosto",
        "Setembro",
        "Outubro",
        "Novembro",
        "Dezembro"
    ]

    col_mes, col_ano = st.columns(2)

    mes_selecionado = col_mes.selectbox(
        "Mês",
        meses,
        index=hoje.month - 1,
        key="relatorio_mes"
    )

    ano_selecionado = col_ano.number_input(
        "Ano",
        min_value=2025,
        max_value=2100,
        value=hoje.year,
        step=1,
        key="relatorio_ano"
    )

    numero_mes = meses.index(
        mes_selecionado
    ) + 1

    ultimo_dia = calendar.monthrange(
        int(ano_selecionado),
        numero_mes
    )[1]

    data_inicio = (
        f"{int(ano_selecionado)}-"
        f"{numero_mes:02d}-01"
    )

    data_fim = (
        f"{int(ano_selecionado)}-"
        f"{numero_mes:02d}-"
        f"{ultimo_dia:02d}"
    )

    st.caption(
        f"Período: {mes_selecionado} de "
        f"{int(ano_selecionado)}"
    )

    aba_geral, aba_pilates, aba_fisio, aba_despesas = st.tabs(
        [
            "📊 Visão geral",
            "💰 Pilates",
            "🩺 Fisioterapia",
            "💸 Despesas"
        ]
    )

    # =========================
    # CONSULTAS DO MÊS
    # =========================

    cursor.execute("""
        SELECT
            COUNT(*),
            SUM(valor),
            SUM(valor_taxa),
            SUM(valor_liquido)
        FROM financeiro
        WHERE status = 'Pago'
        AND data_pagamento BETWEEN ? AND ?
    """, (
        data_inicio,
        data_fim
    ))

    resumo_pilates = cursor.fetchone()

    qtd_pagamentos = resumo_pilates[0] or 0
    bruto_pilates = resumo_pilates[1] or 0
    taxas_pilates = resumo_pilates[2] or 0
    liquido_pilates = resumo_pilates[3] or 0

    cursor.execute("""
        SELECT
            SUM(valor)
        FROM financeiro
        WHERE status = 'Pendente'
        AND data_pagamento BETWEEN ? AND ?
    """, (
        data_inicio,
        data_fim
    ))

    pendente_pilates = (
        cursor.fetchone()[0] or 0
    )

    cursor.execute("""
        SELECT
            COUNT(*),
            SUM(valor),
            SUM(valor_taxa),
            SUM(valor_liquido)
        FROM fisioterapia
        WHERE data BETWEEN ? AND ?
    """, (
        data_inicio,
        data_fim
    ))

    resumo_fisio = cursor.fetchone()

    qtd_fisio = resumo_fisio[0] or 0
    bruto_fisio = resumo_fisio[1] or 0
    taxas_fisio = resumo_fisio[2] or 0
    liquido_fisio = resumo_fisio[3] or 0

    cursor.execute("""
        SELECT
            COUNT(*),
            SUM(valor)
        FROM despesas
        WHERE data BETWEEN ? AND ?
    """, (
        data_inicio,
        data_fim
    ))

    resumo_despesas = cursor.fetchone()

    qtd_despesas = resumo_despesas[0] or 0
    total_despesas = resumo_despesas[1] or 0

    receita_total = (
        liquido_pilates
        + liquido_fisio
    )

    resultado_mes = (
        receita_total
        - total_despesas
    )

    # =========================
    # ABA 1 - VISÃO GERAL
    # =========================
    with aba_geral:
        st.subheader("Visão geral do mês")

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Receita Pilates",
            f"R$ {liquido_pilates:.2f}"
        )

        col2.metric(
            "Receita Fisioterapia",
            f"R$ {liquido_fisio:.2f}"
        )

        col3.metric(
            "Receita total",
            f"R$ {receita_total:.2f}"
        )

        col4, col5, col6 = st.columns(3)

        col4.metric(
            "Despesas",
            f"R$ {total_despesas:.2f}"
        )

        col5.metric(
            "Resultado do mês",
            f"R$ {resultado_mes:.2f}"
        )

        col6.metric(
            "Pagamentos pendentes",
            f"R$ {pendente_pilates:.2f}"
        )

        st.divider()

        col7, col8, col9 = st.columns(3)

        col7.metric(
            "Pagamentos Pilates",
            qtd_pagamentos
        )

        col8.metric(
            "Atendimentos Fisio",
            qtd_fisio
        )

        col9.metric(
            "Despesas registradas",
            qtd_despesas
        )         
        st.divider()
        st.subheader("💳 Recebimentos por forma de pagamento")

        # =========================
        # PILATES POR FORMA
        # =========================
        st.markdown("### Pilates")

        cursor.execute("""
            SELECT
                forma_pagamento,
                COUNT(*),
                SUM(valor),
                SUM(valor_taxa),
                SUM(valor_liquido)
            FROM financeiro
            WHERE status = 'Pago'
            AND data_pagamento BETWEEN ? AND ?
            GROUP BY forma_pagamento
            ORDER BY forma_pagamento
        """, (
            data_inicio,
            data_fim
        ))

        formas_pilates = cursor.fetchall()

        if len(formas_pilates) == 0:
            st.info(
                "Nenhum pagamento de Pilates nesse período."
            )

        else:
            colunas = st.columns(4)

            for indice, item in enumerate(formas_pilates):
                forma = item[0] or "Não informado"
                quantidade = item[1] or 0
                bruto = item[2] or 0
                taxas = item[3] or 0
                liquido = item[4] or 0

                coluna = colunas[indice % 4]

                with coluna:
                    with st.container(border=True):
                        st.markdown(
                            f"### {forma}"
                        )

                        st.write(
                            f"**Pagamentos:** {quantidade}"
                        )

                        st.write(
                            f"**Bruto:** R$ {bruto:.2f}"
                        )

                        st.write(
                            f"**Taxas:** R$ {taxas:.2f}"
                        )

                        st.write(
                            f"**Líquido:** R$ {liquido:.2f}"
                        )

        st.divider()

        # =========================
        # FISIOTERAPIA POR FORMA
        # =========================
        st.markdown("### Fisioterapia")

        cursor.execute("""
            SELECT
                forma_pagamento,
                COUNT(*),
                SUM(valor),
                SUM(valor_taxa),
                SUM(valor_liquido)
            FROM fisioterapia
            WHERE data BETWEEN ? AND ?
            GROUP BY forma_pagamento
            ORDER BY forma_pagamento
        """, (
            data_inicio,
            data_fim
        ))

        formas_fisio = cursor.fetchall()

        if len(formas_fisio) == 0:
            st.info(
                "Nenhum pagamento de Fisioterapia nesse período."
            )

        else:
            colunas = st.columns(4)

            for indice, item in enumerate(formas_fisio):
                forma = item[0] or "Não informado"
                quantidade = item[1] or 0
                bruto = item[2] or 0
                taxas = item[3] or 0
                liquido = item[4] or 0

                coluna = colunas[indice % 4]

                with coluna:
                    with st.container(border=True):
                        st.markdown(
                            f"### {forma}"
                        )

                        st.write(
                            f"**Atendimentos:** {quantidade}"
                        )

                        st.write(
                            f"**Bruto:** R$ {bruto:.2f}"
                        )

                        st.write(
                            f"**Taxas:** R$ {taxas:.2f}"
                        )

                        st.write(
                            f"**Líquido:** R$ {liquido:.2f}"
                        )

    # =========================
    # ABA 2 - PILATES
    # =========================
    with aba_pilates:
        st.subheader("Financeiro do Pilates")

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Bruto",
            f"R$ {bruto_pilates:.2f}"
        )

        col2.metric(
            "Taxas",
            f"R$ {taxas_pilates:.2f}"
        )

        col3.metric(
            "Líquido",
            f"R$ {liquido_pilates:.2f}"
        )

        col4.metric(
            "Pendente",
            f"R$ {pendente_pilates:.2f}"
        )

        st.divider()

        # =========================
        # RESUMO POR FORMA DE PAGAMENTO
        # =========================
        st.subheader(
            "💳 Recebimentos por forma de pagamento"
        )

        cursor.execute("""
            SELECT
                forma_pagamento,
                COUNT(*),
                SUM(valor),
                SUM(valor_taxa),
                SUM(valor_liquido)
            FROM financeiro
            WHERE status = 'Pago'
            AND data_pagamento BETWEEN ? AND ?
            GROUP BY forma_pagamento
            ORDER BY forma_pagamento
        """, (
            data_inicio,
            data_fim
        ))

        pagamentos_por_forma = cursor.fetchall()

        if len(pagamentos_por_forma) == 0:
            st.info(
                "Nenhum pagamento recebido nesse período."
            )

        else:
            colunas_formas = st.columns(4)

            for indice, forma in enumerate(
                pagamentos_por_forma
            ):
                forma_pagamento = (
                    forma[0]
                    or "Não informado"
                )

                quantidade = forma[1] or 0
                bruto = forma[2] or 0
                taxas = forma[3] or 0
                liquido = forma[4] or 0

                coluna = colunas_formas[
                    indice % 4
                ]

                with coluna:
                    with st.container(
                        border=True
                    ):
                        st.markdown(
                            f"### {forma_pagamento}"
                        )

                        st.metric(
                            "Pagamentos",
                            quantidade
                        )

                        st.write(
                            f"**Bruto:** "
                            f"R$ {bruto:.2f}"
                        )

                        st.write(
                            f"**Taxas:** "
                            f"R$ {taxas:.2f}"
                        )

                        st.write(
                            f"**Líquido:** "
                            f"R$ {liquido:.2f}"
                        )

        st.divider()
        st.subheader("Pagamentos do período")

        cursor.execute("""
            SELECT
                a.nome,
                f.valor,
                f.valor_taxa,
                f.valor_liquido,
                f.data_pagamento,
                f.forma_pagamento,
                f.status,
                f.plano
            FROM financeiro f
            INNER JOIN alunos a
                ON f.aluno_id = a.id
            WHERE f.data_pagamento
            BETWEEN ? AND ?
            ORDER BY f.data_pagamento DESC
        """, (
            data_inicio,
            data_fim
        ))

        pagamentos_mes = cursor.fetchall()

        if len(pagamentos_mes) == 0:
            st.info(
                "Nenhum pagamento nesse período."
            )

        else:
            for pagamento in pagamentos_mes:
                plano = (
                    pagamento[7]
                    or "Não informado"
                )

                st.write(
                    f"**{pagamento[0]}** | "
                    f"{plano} | "
                    f"R$ {pagamento[1]:.2f} | "
                    f"Líquido: R$ {(pagamento[3] or 0):.2f} | "
                    f"{pagamento[4]} | "
                    f"{pagamento[5]} | "
                    f"{pagamento[6]}"
                )

    # =========================
    # ABA 3 - FISIOTERAPIA
    # =========================
    with aba_fisio:
        st.subheader(
            "Relatório de Fisioterapia"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Atendimentos",
            qtd_fisio
        )

        col2.metric(
            "Bruto",
            f"R$ {bruto_fisio:.2f}"
        )

        col3.metric(
            "Taxas",
            f"R$ {taxas_fisio:.2f}"
        )

        col4.metric(
            "Líquido",
            f"R$ {liquido_fisio:.2f}"
        )

        st.divider()
        st.subheader(
            "Atendimentos do período"
        )

        cursor.execute("""
            SELECT
                paciente,
                data,
                valor,
                valor_liquido,
                forma_pagamento,
                profissional
            FROM fisioterapia
            WHERE data BETWEEN ? AND ?
            ORDER BY data DESC
        """, (
            data_inicio,
            data_fim
        ))

        fisio_mes = cursor.fetchall()

        if len(fisio_mes) == 0:
            st.info(
                "Nenhum atendimento nesse período."
            )

        else:
            for atendimento in fisio_mes:
                st.write(
                    f"**{atendimento[0]}** | "
                    f"{atendimento[1]} | "
                    f"R$ {atendimento[2]:.2f} | "
                    f"Líquido: R$ {(atendimento[3] or 0):.2f} | "
                    f"{atendimento[4]} | "
                    f"{atendimento[5]}"
                )

    # =========================
    # ABA 4 - DESPESAS
    # =========================
    with aba_despesas:
        st.subheader(
            "Relatório de Despesas"
        )

        col1, col2 = st.columns(2)

        col1.metric(
            "Quantidade de despesas",
            qtd_despesas
        )

        col2.metric(
            "Total de despesas",
            f"R$ {total_despesas:.2f}"
        )

        st.divider()
        st.subheader(
            "Despesas do período"
        )

        cursor.execute("""
            SELECT
                descricao,
                categoria,
                valor,
                data,
                forma_pagamento
            FROM despesas
            WHERE data BETWEEN ? AND ?
            ORDER BY data DESC
        """, (
            data_inicio,
            data_fim
        ))

        despesas_mes = cursor.fetchall()

        if len(despesas_mes) == 0:
            st.info(
                "Nenhuma despesa nesse período."
            )

        else:
            for despesa in despesas_mes:
                st.write(
                    f"**{despesa[0]}** | "
                    f"{despesa[1]} | "
                    f"R$ {despesa[2]:.2f} | "
                    f"{despesa[3]} | "
                    f"{despesa[4]}"
                )