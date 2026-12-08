<p align="center">
  <img src="docs/img/banner.jpg" alt="Fita — baixe, converta, comprima e transcreva mídia no seu PC" width="100%">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Português (Brasil)</b>
</p>

<p align="center">
  <a href="https://github.com/rajadomesmo/fita/releases/latest"><img alt="Baixar para Windows" src="https://img.shields.io/badge/Baixar-Windows%2010%2F11-76E5BA?style=for-the-badge&logo=windows&logoColor=0A1317&labelColor=111E23"></a>
  <img alt="Licença: MIT" src="https://img.shields.io/badge/Licen%C3%A7a-MIT-76E5BA?style=for-the-badge&labelColor=111E23">
</p>

# Fita

O **Fita** é um app gratuito e open source para Windows que junta as tarefas de mídia do dia a dia numa janela só — e faz tudo no seu próprio PC:

- **Baixar** vídeos, áudios e fotos do YouTube, Instagram, Facebook, X, TikTok e centenas de outros sites.
- **Transcrever** vídeo e áudio para Markdown com marcações de tempo, offline, com o Whisper large-v3-turbo (rápido em placas NVIDIA).
- **Comprimir** vídeos com nota de qualidade medida (VMAF) ou para um tamanho final em MB.
- **Converter** áudio e vídeo entre os formatos comuns (MP3, WAV, M4A, OGG, Opus, FLAC, MP4, MKV, MOV, WEBM, GIF).
- **Comprimir imagens** (JPG, PNG, WebP, AVIF, HEIC…) e tirar metadados ocultos, como a localização GPS.
- **Extrair** a faixa de áudio e quadros dos vídeos.

Sem conta, sem login, sem anúncios, sem telemetria. Os arquivos não saem do seu computador.

A interface está em **português, inglês e espanhol** (troque no rodapé da barra lateral; na primeira abertura o Fita segue o idioma do Windows).

<p align="center"><img src="docs/img/processar.png" alt="Fita - aba Processar" width="90%"></p>

## Baixar

1. Baixe o **`Fita-vX.Y.Z-win64.zip`** (cerca de 21 MB) na [versão mais recente](https://github.com/rajadomesmo/fita/releases/latest).
2. Extraia o zip inteiro onde quiser (Área de Trabalho, Documentos, pen drive — sem instalador e sem permissão de administrador).
3. Abra o **`Fita.exe`**.

Na primeira vez, o Fita oferece baixar as ferramentas básicas (FFmpeg, yt-dlp e ExifTool, ~130 MB). As partes pesadas só são baixadas se você usar — veja [Como o Fita fica leve](#como-o-fita-fica-leve).

**Requisitos:** Windows 10 ou 11, 64 bits. Placa NVIDIA é opcional: deixa a transcrição e a compressão de vídeo bem mais rápidas. Para baixar do YouTube é preciso ter o [Node.js](https://nodejs.org) instalado (o yt-dlp usa para ler as páginas do YouTube).

## O que cada aba faz

| Aba | O que faz |
|---|---|
| **Processar** | Adicione vídeos ou áudios (ou uma pasta inteira) e marque o que quer: **transcrição** em Markdown com marcações de tempo e trechos de baixa confiança sinalizados; **áudio** em WAV 32 bits e/ou MP3 320 kbps; **quadros** em JPG, um a cada 0,1 s ou mais; **compressão de vídeo** por nível (1 = mínima perda … 5 = menor arquivo) ou por tamanho final, com estimativa antes e nota VMAF no fim. Codecs: AV1 (menor arquivo, CPU), H.265 e H.264 (rápidos, GPU NVIDIA). |
| **Baixar** | Cole um ou vários links — até texto bagunçado, como uma lista de abas do navegador; o Fita separa só os links, limpa o lixo de rastreamento e tira repetidos. Modos: vídeo + áudio, só áudio (MP3, M4A, Opus, WAV) ou só vídeo, com escolha de qualidade. Instagram: reels, vídeos, fotos e carrosséis completos no tamanho e na proporção originais; link de perfil salva a foto de perfil. Facebook: vídeos, reels e fotos/posts públicos. O que não vier em H.264/HEVC é convertido para abrir em qualquer lugar. |
| **Converter** | Áudio e vídeo entre os formatos comuns. MKV → MP4 é instantâneo e sem perda quando o vídeo já é H.264/H.265. Nada é sobrescrito. |
| **Imagens** | Comprime fotos mantendo o formato ou convertendo para WebP/AVIF, com largura máxima opcional. Aplica a rotação da foto e tira os metadados (GPS, câmera). Se não ficar menor, guarda o original. |
| **Metadados** | Mostra os dados ocultos do arquivo (GPS, câmera, autor, datas, programa) e grava uma cópia limpa sem recomprimir. Fotos, PDF, MP4 e MOV pelo ExifTool; MKV, WEBM, AVI e áudios pelo FFmpeg. |

Dá para arrastar arquivos (ou links, na aba Baixar) para qualquer tela e trocar de aba com `Ctrl+1` … `Ctrl+5`.

### Telas

<table>
  <tr>
    <td><img src="docs/img/processar.png" alt="Processar"></td>
    <td><img src="docs/img/baixar.png" alt="Baixar"></td>
  </tr>
  <tr>
    <td><img src="docs/img/converter.png" alt="Converter"></td>
    <td><img src="docs/img/imagens.png" alt="Imagens"></td>
  </tr>
</table>

## Como o Fita fica leve

O zip tem só o app, uma cópia própria do Python 3.12 e algumas bibliotecas pequenas (~55 MB extraído). Tudo o que é pesado vem da **fonte oficial** na primeira vez que uma função precisa, é conferido e fica guardado dentro da pasta do Fita:

| Componente | Tamanho | Quando | Fonte |
|---|---|---|---|
| FFmpeg + FFprobe, yt-dlp, ExifTool | ~130 MB | primeira abertura | BtbN/FFmpeg-Builds, releases do yt-dlp, exiftool.org |
| Transcrição (faster-whisper + Whisper large-v3-turbo) | ~1,7 GB | primeira transcrição | PyPI (versões fixas + SHA-256) e Hugging Face |
| Aceleração NVIDIA (cuBLAS + cuDNN) | ~1,25 GB | primeira transcrição, só com placa NVIDIA, opcional | PyPI (versões fixas + SHA-256) |

Os downloads vão para uma pasta temporária e só entram no lugar quando terminam, então um download cancelado ou com erro nunca deixa nada quebrado. Versões e hashes exatos ficam em [`app/components_lock.json`](app/components_lock.json).

Para desinstalar, feche o Fita e apague a pasta dele. Se criou o atalho no menu Iniciar, remova em `%APPDATA%\Microsoft\Windows\Start Menu\Programs`.

## Privacidade

- Sem conta e sem login. Instagram e Facebook são lidos como um visitante deslogado vê.
- Sem telemetria nem estatísticas. O único tráfego de rede são os links que você pede para baixar e os downloads de componentes da tabela acima.
- Em alguns posts do Facebook o Fita abre a página de forma invisível no Chrome, Edge ou Brave instalado, com um perfil temporário, sem os seus logins.

## Compilar a partir do código

O Fita é Python puro (Tkinter) mais um launcher pequeno em C#.

```powershell
git clone https://github.com/rajadomesmo/fita.git
cd fita
```

1. Coloque um Python 3.12 (64 bits, com Tcl/Tk) em `runtime\` — por exemplo, copiando a pasta de uma instalação do python.org.
2. Instale as bibliotecas da janela em `app\lib`:
   ```powershell
   runtime\python.exe -m pip install --target app\lib pillow tkinterdnd2 truststore
   ```
3. Rode: `runtime\pythonw.exe app\ui.py` (o app baixa o FFmpeg e o resto no primeiro uso).
4. Opcional — gerar o launcher e o zip de release:
   ```powershell
   powershell -ExecutionPolicy Bypass -File launcher\build.ps1
   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -Version 1.0.0
   ```
5. Para mudar as versões fixas dos componentes, edite `tools\make_lock.py` e rode `runtime\python.exe -I tools\make_lock.py`.

### Estrutura

```
app/
  ui.py, ui_kit.py, pages.py   janela, componentes visuais e as abas
  backend.py                   processamento: transcrição, áudio, quadros, compressão (FFmpeg / faster-whisper)
  downloader.py                yt-dlp, extração de links, conversão para H.264
  instagram.py, facebook.py    fotos, carrosséis e foto de perfil
  converter.py, images.py, metadata.py
  components.py, components_ui.py, components_lock.json   downloads sob demanda
launcher/Fita.cs               código do Fita.exe (compilado com o compilador C# que vem no Windows)
tools/                         scripts de release e do arquivo de versões
```

## Próximos passos

- Baixar tudo de um perfil do Instagram (posts, reels, stories, destaques), com opção de só os últimos 15/30/60 dias — exige login pelos cookies do seu próprio navegador.

Issues e pull requests são bem-vindos.

## Licença

O Fita é distribuído sob a [licença MIT](LICENSE). Ele se apoia em ótimos projetos open source (FFmpeg, yt-dlp, ExifTool, Whisper, faster-whisper, Python, Pillow…); veja as licenças deles em [THIRD_PARTY.md](THIRD_PARTY.md). Baixe só conteúdo que você tem direito de baixar.
