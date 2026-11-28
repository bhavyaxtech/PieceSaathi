import { useCallback, useEffect, useRef, useState } from "react";

export function useSettlementAudio() {
  const clip = useRef<{ audio: HTMLAudioElement; url: string } | null>(null);
  const generation = useRef(0);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState(false);

  const stop = useCallback(() => {
    generation.current++;
    if (clip.current) {
      clip.current.audio.pause();
      URL.revokeObjectURL(clip.current.url);
      clip.current = null;
    }
    setSpeaking(false);
  }, []);

  const play = useCallback(async (fetchAudio: () => Promise<Blob>) => {
    stop();
    setError(false);
    const current = generation.current;
    try {
      const blob = await fetchAudio();
      if (current !== generation.current) return;
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      clip.current = { audio, url };
      audio.onended = stop;
      audio.onerror = () => { stop(); setError(true); };
      await audio.play();
      if (current === generation.current) setSpeaking(true);
    } catch {
      if (current === generation.current) { stop(); setError(true); }
    }
  }, [stop]);

  useEffect(() => stop, [stop]);
  return { play, stop, speaking, error };
}
