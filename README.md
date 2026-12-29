# Tech English Interview Trainer (Fedora Linux / GNOME / Wayland)

Aplicativo desktop leve em Python desenvolvido especificamente para treinar memorização de inglês técnico para entrevistas internacionais de alto nível em **Arquitetura de Integração** (MuleSoft, API Security, CloudHub 2.0, DataWeave, MCP / AI Agents e SAP CPI).

---

## 🚀 Requisitos Funcionais Atendidos

1. **Execução em Segundo Plano & Agendamento:**
   - Roda em background na barra de sistema (`system tray`) do GNOME.
   - Dispara popups flutuantes periodicamente (padrão: a cada **25 minutos**, totalmente configurável).
   - Menu rápido na bandeja: **Mostrar próximo agora**, **Pausar por 1 hora**, **Configurar intervalo**, **Gerar Frase com Gemini** e **Sair**.
   - Inicialização automática com a sessão do GNOME (`~/.config/autostart/`).

2. **Popup Flutuante em Dark Mode (Wayland Compatível):**
   - Janela compacta no canto superior direito.
   - **Não rouba o foco** agressivamente enquanto você digita no teclado.
   - Exibe a categoria, frase curta em inglês (1-2 frases naturais de entrevista), botão **▶ Ouvir** (com áudio natural via Google TTS / mpv / ffplay), botão **Traduzir / Dica** (recolhível com tradução em português e dica de uso) e botões **Entendi (Próximo)** e **Repetir depois**.

3. **Banco de Frases & IA (Gemini):**
   - Acompanha `phrases.json` populado com **30 frases de alto nível** para arquitetos e desenvolvedores seniores.
   - Recurso integrado para gerar novas frases automaticamente informando sua `GEMINI_API_KEY`.

---

## 🛠️ Instalação Rápida

1. Torne o script de instalação executável e rode-o:
   ```bash
   chmod +x install.sh
   ./install.sh
   ```

2. O script irá:
   - Verificar e instalar dependências de áudio (`ffmpeg`/`ffplay`/`mpv`).
   - Instalar `PySide6` via pip.
   - Registrar o inicializador automático no GNOME.

---

## 🎮 Como Usar

- **Iniciar manualmente:**
  ```bash
  python3 app.py &
  ```
- **Gerar novas frases com Gemini (Opcional):**
  Defina sua chave de API no ambiente antes de abrir o app ou usá-lo pelo menu:
  ```bash
  export GEMINI_API_KEY="sua-chave-aqui"
  python3 app.py &
  ```
