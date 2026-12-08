import tempfile
from pathlib import Path
from i18n import tr

VIDEO_EXTENSIONS = {
    '.mp4', '.m4v', '.mov', '.mkv', '.webm', '.avi', '.mts', '.m2ts', '.ts', '.wmv', '.flv',
    '.3gp', '.3g2', '.mpg', '.mpeg', '.vob', '.ogv', '.mxf', '.f4v', '.asf', '.divx',
}
AUDIO_EXTENSIONS = {
    '.mp3', '.wav', '.m4a', '.m4b', '.aac', '.flac', '.ogg', '.oga', '.opus', '.wma', '.aiff',
    '.aif', '.aifc', '.amr', '.ac3', '.eac3', '.dts', '.mka', '.ape', '.wv', '.caf', '.mp2',
    '.weba', '.spx', '.au', '.3ga', '.mpc', '.tta', '.gsm',
}
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS

def timecode(seconds):
    milliseconds = max(0, round(seconds * 1000))
    total_seconds, fraction = divmod(milliseconds, 1000)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{fraction:03d}"


def needs_review(segment):
    words = segment.words or []
    low_probability = sum(word.probability < 0.55 for word in words)
    return segment.avg_logprob < -0.85 or bool(words and low_probability / len(words) >= 0.25)


def write_markdown(target, markdown):
    with tempfile.TemporaryDirectory(prefix=".md-", dir=target.parent) as staging:
        draft = Path(staging) / "transcricao.md"
        draft.write_text(markdown, encoding="utf-8")
        try:
            draft.rename(target)
        except FileExistsError:
            if target.is_file():
                return False
            raise
    return True


def transcript_worker(model, args, video, target):
    import av
    from faster_whisper.audio import decode_audio

    if target.is_file():
        return tr("Já concluído.")
    lines = [f"# {video.stem}", ""]
    with av.open(str(video)) as container:
        has_audio = bool(container.streams.audio)
    if not has_audio:
        lines.append(tr("O arquivo não contém faixa de áudio."))
        status = tr("Sem faixa de áudio.")
    else:
        audio = decode_audio(str(video), sampling_rate=16000)
        if audio.size and abs(audio).max() >= 0.002:
            segment_iter, info = model.transcribe(
                audio, language=None if args.idioma == "auto" else args.idioma,
                task="transcribe", beam_size=5, temperature=0.0,
                condition_on_previous_text=False, word_timestamps=True,
                initial_prompt=args.initial_prompt,
                vad_filter=not args.sem_vad,
                vad_parameters={"threshold": 0.42, "min_silence_duration_ms": 700, "speech_pad_ms": 350},
            )
            segments = [segment for segment in segment_iter if segment.text.strip()]
        else:
            segments = []
        if not segments:
            lines.append(tr("**Revisar:** o modelo não detectou fala."))
            status = tr("Sem fala detectada.")
        else:
            review_count = sum(needs_review(segment) for segment in segments)
            lines.extend([tr("Idioma: `{language}` · Modelo: `{modelo}`", language=info.language, modelo=args.modelo), ""])
            if review_count:
                lines.extend([tr("Trechos marcados com **revisar** têm baixa confiança estimada."), ""])
            for segment in segments:
                start, end = timecode(segment.start), timecode(segment.end)
                flag = " **[revisar]**" if needs_review(segment) else ""
                lines.extend([f"**{start} → {end}**{flag}  ", segment.text.strip(), ""])
            status = tr("{count} trechos, {review_count} sinalizados para revisão.", count=len(segments), review_count=review_count)
    if not write_markdown(target, "\n".join(lines) + "\n"):
        return tr("Concluído por outra execução.")
    return status



