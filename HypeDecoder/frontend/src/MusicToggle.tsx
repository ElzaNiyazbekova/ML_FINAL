import { Music2, VolumeX } from "lucide-react";
import { useRef, useState } from "react";
import { t } from "./i18n";
import melody from "./cute-lofi.mp3";

export function MusicToggle() {
  const track = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const label = playing ? t("Pause music") : t("Play music");

  async function toggle() {
    const audio = track.current;
    if (!audio) return;
    if (!audio.paused) {
      audio.pause();
      return;
    }
    setFailed(false);
    audio.volume = 0.2;
    try {
      await audio.play();
    } catch {
      setFailed(true);
    }
  }

  return (
    <>
      <audio ref={track} src={melody} preload="none" loop
        onPlaying={() => setPlaying(true)} onPause={() => setPlaying(false)} />
      <button type="button" className="music-toggle" aria-label={label}
        title={label} aria-pressed={playing} onClick={toggle}>
        {playing ? <Music2 size={16} /> : <VolumeX size={16} />}
      </button>
      {failed && <small role="alert">{t("Music unavailable")}</small>}
    </>
  );
}
