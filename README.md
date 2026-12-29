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
    ├── obsidian/
    │   ├── builder.py            # ObsidianLinkBuilder (obsidian://, [[wikilinks]]) + ObsidianNoteBuilder
    │   └── service.py            # ObsidianService (upsert no vault, Study Hub MOC e exportação)
    └── ui/
        ├── popup.py              # PopupWidget (card flutuante dark mode + ações Obsidian)
        ├── dialogs.py            # SettingsDialog (intervalo, voz, IA, Obsidian) e AIGeneratorDialog
        └── tray_app.py           # TechEnglishTrayApp (composition root, tray, exportação e timer)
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

## 📝 Integração com Obsidian (Links e Notas de Estudo)

Você pode criar links e notas de estudo com *active recall* (callouts recolhíveis `> [!note]-` e `> [!tip]-`, checklists de *shadowing* e índice **Tech English Hub**) diretamente no seu Vault do Obsidian:

1. Abra **Configurações (Intervalo, Voz, IA e Obsidian)...** no ícone da bandeja.
2. Informe o **Nome do Vault** e/ou selecione a **Pasta do Vault** (ex.: `/home/usuario/Obsidian/Estudos`), a subpasta de notas (padrão `Tech English`) e o modo (**Por categoria + Study Hub** ou **Uma nota por frase + Study Hub**).
3. No popup de cada frase:
   - **📝 Estudar no Obsidian**: cria/atualiza a nota Markdown no seu vault (sem duplicar frases) e abre direto no Obsidian via `obsidian://open` (ou via `obsidian://new` se só o nome do Vault estiver definido).
   - **🔗 Copiar Link**: copia o `[[wikilink]]` + link clicável `[...](obsidian://open?...)` pronto para colar em qualquer nota.
4. No menu da bandeja, use **📚 Exportar Banco para o Obsidian** para gerar o `Tech English Hub.md` com links para todas as categorias e frases de uma vez.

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
