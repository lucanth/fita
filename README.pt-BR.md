<p align="center">
  <img src="docs/img/banner.jpg" alt="Fita — baixe, converta, comprima e transcreva mídia no seu PC" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Português (Brasil)</b>
</p>

<p align="center">
  <a href="https://github.com/lucanth/fita/releases/latest"><img alt="Baixar para Windows" src="https://img.shields.io/badge/Baixar-Windows%2010%2F11-76E5BA?style=for-the-badge&logo=windows&logoColor=0A1317&labelColor=111E23"></a>
  <img alt="Licença: MIT" src="https://img.shields.io/badge/Licen%C3%A7a-MIT-76E5BA?style=for-the-badge&labelColor=111E23">
</p>

# Fita

O **Fita** é um app gratuito e open source para Windows que junta as tarefas de mídia do dia a dia numa janela só — e faz tudo no seu próprio PC:

- **Baixar** vídeos, áudios e fotos do YouTube, Instagram, Facebook, X, TikTok e centenas de outros sites.
- **Transcrever** vídeo e áudio para Markdown com marcações de tempo, offline, com o Whisper large-v3-turbo (rápido em placas NVIDIA).
- **Comprimir** vídeos com nota de qualidade medida (VMAF) ou para um tamanho final em MB.
- **Converter** áudio e vídeo entre os formatos comuns (MP3, WAV, M4A, OGG, Opus, FLAC, MP4, MKV, MOV, WEBM, GIF) e imagens (JPG, PNG, WebP, AVIF, GIF, BMP, TIFF, ICO; HEIC na entrada).
- **Comprimir imagens** (JPG, PNG, WebP, AVIF, HEIC…) e tirar metadados ocultos, como a localização GPS.
- **Extrair** a faixa de áudio e quadros dos vídeos.

Sem conta, sem login, sem anúncios, sem telemetria. Os arquivos não saem do seu computador.

A interface está em **português, inglês e espanhol** (troque no rodapé da barra lateral; na primeira abertura o Fita segue o idioma do Windows).

<p align="center"><img src="docs/img/comprimir.png" alt="Fita - Comprimir vídeo" width="90%"></p>

## Baixar

Pegue na [última versão](https://github.com/lucanth/fita/releases/latest), de duas formas:

- **`Fita-Setup-X.Y.Z.exe`** (cerca de 18 MB) — o instalador. Instala só para o seu usuário (sem pedir administrador) em `%LOCALAPPDATA%\Programs\Fita`, cria atalho no menu Iniciar e uma entrada em *Aplicativos instalados* com desinstalador.
- **`Fita-vX.Y.Z-win64.zip`** — portátil: extraia onde quiser (Desktop, pendrive…) e abra o `Fita.exe`.

Na primeira abertura, um **assistente de instalação** verifica o seu PC e mostra o que já existe e o que falta: as ferramentas obrigatórias (FFmpeg, yt-dlp e ExifTool; ele oferece usar o FFmpeg que já está no PC quando tiver os codificadores que o Fita precisa) e os extras opcionais (transcrição, aceleração NVIDIA, motor JavaScript para o YouTube). Um botão instala o necessário; dá para pular e instalar depois em **Componentes**.

**Requisitos:** Windows 10 ou 11, 64 bits, com o Microsoft Edge WebView2 (já vem no Windows 11 e no Windows 10 atualizado). Placa NVIDIA é opcional: deixa a transcrição e a compressão de vídeo bem mais rápidas. Baixar do YouTube exige um motor JavaScript: o Fita usa o Node.js ou o Deno que achar no PC, ou baixa o Deno para você.

## O que cada tela faz

| Tela | O que faz |
|---|---|
| **Início** | O trabalho do dia a dia com seus vídeos, em blocos que você marca e abre: **Transcrição** (Markdown com marcações de tempo e trechos de baixa confiança sinalizados; offline, Whisper large-v3-turbo, rápido em NVIDIA), **Quadros** (uma imagem a cada 0,1–60 s em JPG, WebP ou AVIF) e **Áudio** (MP3, WAV, M4A, OGG, Opus ou FLAC). Marque um ou mais: rodam em fila e cada um salva na sua subpasta (`Transcrições`, `Quadros`, `Áudio`). |
| **Baixar** | Cole um ou vários links — até texto bagunçado, como uma lista de abas do navegador; o Fita separa os links, limpa rastreadores e remove repetidos. Modos: vídeo + áudio, só áudio (MP3, M4A, Opus, WAV) ou só vídeo, com escolha de qualidade. O Instagram funciona **só com o link, sem login**: reels, vídeos, fotos e carrosséis completos no tamanho e proporção originais; link de perfil salva a foto de perfil. **Perfil completo (só Instagram, opcional):** ligue a opção, entre uma vez numa janela do Fita, e o link de um perfil salva tudo numa pasta com o nome da conta: a foto de perfil em tamanho cheio e as subpastas `Posts`, `Reels`, `Marcados`, `Destaques` (uma pasta por destaque) e `Tudo`. O Fita navega pelo perfil como uma pessoa, em ritmo humano, e para no primeiro sinal de limite. Facebook: vídeos, reels e fotos/posts públicos. |
| **Comprimir vídeo** | Por nível de qualidade (1 = menor perda … 5 = menor arquivo) **ou por tamanho final em MB**, que é respeitado (codificação em bitrate constante, uma nova tentativa automática se passar, vídeo copiado sem mexer quando já cabe). Estimativa prévia e nota VMAF no fim. Codecs: AV1 (menor, CPU), H.265 e H.264 (rápidos, GPU NVIDIA). |
| **Converter** | *Formato* (vídeo; MKV → MP4 é instantâneo e sem perda quando o vídeo já é H.264/H.265; imagens para JPG, PNG, WebP, WebP sem perda, AVIF, GIF, BMP, TIFF ou ICO, mantendo transparência e animação do GIF onde o formato aceita). Salvo na subpasta `Convertidos`; nada é sobrescrito. |
| **Imagens** | Comprime fotos, mantendo o formato ou convertendo para WebP/AVIF, com largura máxima opcional. Mantém o original se o resultado não ficar menor. |
| **Metadados** | Mostra os dados escondidos no arquivo (GPS, câmera, autor, datas, software) e salva uma cópia limpa sem recodificar. |
| **Atividade** | Uma fila só para tudo: *Fazendo / Na fila / Prontos*, com cancelar e "mostrar na pasta". |
| **Componentes** | O que o Fita usa por baixo dos panos, com versão e tamanho em disco: instalar, atualizar ou remover cada peça (o que for removido vai para a Lixeira). |

Arraste arquivos (ou links, em Baixar) para qualquer tela. `Ctrl+1` … `Ctrl+7` trocam de tela.

### Telas

<table>
  <tr>
    <td><img src="docs/img/baixar.png" alt="Baixar"></td>
    <td><img src="docs/img/comprimir.png" alt="Comprimir vídeo"></td>
  </tr>
  <tr>
    <td><img src="docs/img/atividade.png" alt="Atividade"></td>
    <td><img src="docs/img/componentes.png" alt="Componentes"></td>
  </tr>
  <tr>
    <td><img src="docs/img/converter.png" alt="Converter"></td>
    <td><img src="docs/img/metadados.png" alt="Metadados"></td>
  </tr>
</table>

## Como o Fita fica leve

O instalador e o zip trazem só o app, uma cópia própria do Python 3.12 e algumas bibliotecas pequenas (~45 MB instalado). Tudo que é pesado vem da **fonte oficial** quando você pede, é verificado e fica dentro da pasta do Fita:

| Componente | Tamanho | Fonte |
|---|---|---|
| FFmpeg + FFprobe | ~105 MB | BtbN/FFmpeg-Builds |
| yt-dlp | ~20 MB | releases do yt-dlp |
| ExifTool | ~12 MB | exiftool.org |
| Transcrição (faster-whisper + Whisper large-v3-turbo) | ~1,7 GB | PyPI (versões fixas + SHA-256) e Hugging Face |
| Aceleração NVIDIA (cuBLAS + cuDNN), opcional, só com placa NVIDIA | ~1,25 GB | PyPI (versões fixas + SHA-256) |
| Deno, opcional, só se o PC não tiver Node.js/Deno | ~45 MB | releases do denoland/deno |

Os downloads vão para uma pasta temporária e só entram no lugar quando terminam, então um download cancelado ou com falha nunca deixa a instalação quebrada. Versões e hashes exatos ficam em [`app/components_lock.json`](app/components_lock.json).

**Desinstalar:** *Configurações → Aplicativos → Fita* (instalador) ou apague a pasta (zip). Os componentes baixados ficam dentro dela e vão junto.

**Memória e velocidade:** a janela é o Microsoft WebView2 (o motor do Edge), então o Fita usa cerca de 350 MB de RAM aberto e abre em uns 2,5 s; o trabalho em si (FFmpeg, Whisper) não mudou.

## Privacidade

- Sem conta e sem login por padrão. Instagram e Facebook são lidos como um visitante deslogado vê.
- O perfil completo do Instagram, opcional, usa uma sessão que você cria entrando numa janela do Fita. Ela fica só no seu PC (`data\` ao lado do app), só é usada com essa opção ligada, e "Sair do Instagram" apaga a sessão. Se for baixar muito, use uma conta secundária: o Instagram pode limitar contas que navegam demais.
- Sem telemetria nem estatísticas. O único tráfego de rede são os links que você pede para baixar e os downloads de componentes da tabela acima. O Fita também pergunta ao GitHub, uma vez ao abrir, se há versão nova (um pedido anônimo, sem enviar nada); se houver, aparece o botão "Nova versão" na barra lateral. Desligue com `"check_updates": false` em `fita_settings.json`.
- Em alguns posts do Facebook o Fita abre a página de forma invisível no Chrome, Edge ou Brave instalado, com um perfil temporário, sem os seus logins.

## Compilar a partir do código

O Fita é Python (janela pywebview/WebView2 com interface em HTML/CSS) mais um lançador e um instalador pequenos em C#.

```powershell
git clone https://github.com/lucanth/fita.git
cd fita
```

1. Coloque um Python 3.12 (64 bits) em `runtime\` — por exemplo, copie a pasta de uma instalação do python.org.
2. Instale as bibliotecas da janela em `app\lib`:
   ```powershell
   runtime\python.exe -m pip install --target app\lib pillow truststore pywebview
   ```
3. Rode: `runtime\pythonw.exe app\ui.py` (o assistente baixa FFmpeg e o resto).
4. Opcional — gerar o lançador, o zip e o instalador:
   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -Version 1.2.0
   powershell -ExecutionPolicy Bypass -File installer\build.ps1 -Version 1.2.0
   ```
5. Para mudar as versões fixas dos componentes, edite `tools\make_lock.py` e rode `runtime\python.exe -I tools\make_lock.py`.
6. Traduções: todo texto é `tr("português")` no Python ou `t("português")` em `app/web/app.js`; o `tools\i18n_check.py` falha o build se faltar chave em `app/locales/en.json` ou `es.json`.

### Estrutura

```
app/
  ui.py                        janela (pywebview) e a API Python / fila de trabalhos
  web/                         a interface: index.html, style.css, app.js, flags/
  backend.py                   transcrição, áudio, quadros, compressão (FFmpeg / faster-whisper)
  downloader.py                yt-dlp, extração de links, conversão para H.264
  instagram.py, facebook.py    fotos/carrosséis/foto de perfil
  instagram_full.py            perfil completo do Instagram (logado, navega como pessoa)
  converter.py, images.py, metadata.py
  components.py, components_lock.json   detecção, instalação, atualização e remoção de componentes
launcher/Fita.cs               código do Fita.exe (compilado com o compilador C# do Windows)
installer/Setup.cs             instalador e desinstalador por usuário (mesmo compilador)
tools/                         scripts de release, ícone, lock e testes
```

## Próximos passos

- Stories atuais do Instagram (24 h) ainda não são baixados; os destaques sim.

Issues e pull requests são bem-vindos.

## Licença

O Fita é distribuído sob a [licença MIT](LICENSE). Ele se apoia em ótimos projetos open source (FFmpeg, yt-dlp, ExifTool, Whisper, faster-whisper, Python, Pillow…); veja as licenças deles em [THIRD_PARTY.md](THIRD_PARTY.md). Baixe só conteúdo que você tem direito de baixar.
