import { useCallback, useEffect, useRef, useState } from "react";

export function useSettlementAudio() {
  const clip = useRef<{ audio: HTMLAudioElement; url: string } | null>(null);
  const finishPlayback = useRef<(() => void) | null>(null);
  const generation = useRef(0);
  const [pending, setPending] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState(false);

  const stop = useCallback(() => {
    generation.current++;
    if (clip.current) {
      clip.current.audio.pause();
      URL.revokeObjectURL(clip.current.url);
      clip.current = null;
    }
    finishPlayback.current?.();
    finishPlayback.current = null;
    setPending(false);
    setSpeaking(false);
  }, []);

  const play = useCallback(async (fetchAudio: () => Promise<Blob>, waitForEnd = false) => {
    stop();
    setError(false);
    const current = generation.current;
    setPending(true);
    try {
      const blob = await fetchAudio();
      if (current !== generation.current) return false;
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      clip.current = { audio, url };
      let completed = false;
      audio.onended = () => {
        if (current !== generation.current) return;
        completed = true;
        stop();
      };
      audio.onerror = () => {
        if (current !== generation.current) return;
        stop();
        setError(true);
      };
      const ended = new Promise<void>(resolve => { finishPlayback.current = resolve; });
      await audio.play();
      if (current === generation.current) setPending(false);
      if (waitForEnd) {
        if (current === generation.current) setSpeaking(true);
        await ended;
        return completed;
      }
      if (current === generation.current) setSpeaking(true);
      return current === generation.current;
    } catch {
      if (current === generation.current) { stop(); setError(true); }
      return false;
    }
  }, [stop]);

  useEffect(() => stop, [stop]);
  return { play, stop, pending, speaking, error };
}
