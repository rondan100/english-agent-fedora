# Tech English Interview Trainer (Fedora Linux / GNOME / Wayland)

Aplicativo desktop leve em Python desenvolvido para treinar memorização e pronúncia de inglês técnico para entrevistas internacionais de alto nível em **Arquitetura de Integração** (MuleSoft, API Security, CloudHub 2.0, DataWeave, MCP / AI Agents e SAP CPI).

---

## 🏗️ Arquitetura do Projeto

O código é organizado por **contexto de domínio** aplicando os padrões **Repository**, **Strategy** (TTS com cadeia de fallback + cache) e **Injeção de Dependências**:

```text
.
├── app.py                        # Entrypoint enxuto (compatível com install.sh / autostart)
├── phrases.json                  # Banco de frases técnicas
├── requirements.txt              # Dependências Python (PySide6, edge-tts)
├── install.sh                    # Instalador e autostart GNOME
├── .env.example                  # Modelo para configuração de chave via .env
└── tech_english/
    ├── config/
    │   └── settings.py           # AppConfig (dataclass) + ConfigRepository (JSON, .env e env var)
    ├── phrases/
    │   ├── models.py             # Entidade Phrase
    │   ├── repository.py         # PhraseRepository (persistência e fila embaralhada)
    │   └── ai_generator.py       # GeminiPhraseGenerator (geração de novas frases via Gemini)
    ├── tts/
    │   ├── base.py               # Interface TTSProvider (Strategy) + AudioCache + TTSResult
    │   ├── providers.py          # EdgeTTSProvider, GeminiTTSProvider, GoogleFallbackProvider
    │   ├── player.py             # AudioPlayer (controle thread-safe de ffplay/mpv)
    │   └── service.py            # TTSService (orquestra Strategy + Cache + Fallback)
    └── ui/
        ├── popup.py              # PopupWidget (card flutuante dark mode)
        ├── dialogs.py            # SettingsDialog (intervalo, voz, chave IA) e AIGeneratorDialog
        └── tray_app.py           # TechEnglishTrayApp (composition root, tray e timer)
```

---

## 🔑 Onde colocar a chave da IA (`GEMINI_API_KEY`)

Você pode gerar sua chave gratuitamente no [Google AI Studio](https://aistudio.google.com/apikey) e configurá-la de **qualquer uma das 3 formas** abaixo (ordem de prioridade):

1. **Direto no aplicativo (Recomendado para autostart no GNOME):**
   - Clique no ícone **EN** na barra superior → **Configurações (Intervalo, Voz e IA)...** → cole no campo **Chave API Gemini** e clique em **Salvar**.
   - A chave fica salva apenas localmente em `~/.config/tech-eng-popup/config.json` (com permissão `600`, fora do repositório Git).

2. **Variável de ambiente:**
   ```bash
   export GEMINI_API_KEY="sua-chave-aqui"
   python3 app.py &
   ```

3. **Arquivo `.env` na raiz do projeto:**
   ```bash
   cp .env.example .env
   # Edite o .env colocando GEMINI_API_KEY=sua-chave-aqui
   ```
   *(O arquivo `.env` já está no `.gitignore` e nunca sobe para o GitHub.)*

> A chave da IA habilita tanto a **geração de novas frases** (`gemini-2.5-flash`) quanto o motor opcional **Gemini TTS** (`gemini-2.5-flash-preview-tts`). Sem a chave, o app funciona normalmente usando o **Edge TTS (`MultilingualNeural`)** grátis.

---

## 🛠️ Instalação Rápida

```bash
chmod +x install.sh
./install.sh
```

Para iniciar manualmente:
```bash
python3 app.py &
```
