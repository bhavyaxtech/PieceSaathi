import { useCallback, useEffect, useRef, useState } from "react";

export type MicIssue = "insecure" | "unsupported" | "denied" | "no-device" | "error";
export type RecorderPhase = "idle" | "starting" | "recording";

const MIME_CANDIDATES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
const MAX_MS = 12000;

function pickMime(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  return MIME_CANDIDATES.find((m) => MediaRecorder.isTypeSupported?.(m));
}

export function micSupportIssue(): MicIssue | null {
  if (!window.isSecureContext) return "insecure";
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") return "unsupported";
  return null;
}

export function useRecorder(onBlob: (blob: Blob) => void) {
  const [phase, setPhase] = useState<RecorderPhase>("idle");
  const [issue, setIssue] = useState<MicIssue | null>(() => micSupportIssue());
  const [elapsed, setElapsed] = useState(0);
  const [level, setLevel] = useState(0);

  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const raf = useRef(0);
  const startedAt = useRef(0);
  const opening = useRef(false);
  const stopRequested = useRef(false);
  const discard = useRef(false);
  const onBlobRef = useRef(onBlob);
  onBlobRef.current = onBlob;

  const teardown = useCallback(() => {
    cancelAnimationFrame(raf.current);
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    ctx.current?.close().catch(() => undefined);
    ctx.current = null;
    setLevel(0);
  }, []);

  const stop = useCallback(() => {
    stopRequested.current = true;
    const rec = recorder.current;
    if (rec && rec.state !== "inactive") rec.stop();
  }, []);

  const cancel = useCallback(() => {
    discard.current = true;
    stopRequested.current = true;
    const rec = recorder.current;
    if (rec && rec.state !== "inactive") rec.stop();
  }, []);

  const start = useCallback(async (options?: { autoStop?: boolean; pauseMs?: number; maxMs?: number; onSilence?: () => void; onError?: () => void }) => {
    if (opening.current || recorder.current) return;
    const reportIssue = (issue: MicIssue) => {
      setIssue(issue);
      options?.onError?.();
    };
    const support = micSupportIssue();
    if (support) {
      reportIssue(support);
      return;
    }
    opening.current = true;
    stopRequested.current = false;
    discard.current = false;
    setPhase("starting");
    let media: MediaStream;
    try {
      media = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (err) {
      const name = (err as DOMException)?.name;
      reportIssue(name === "NotAllowedError" || name === "SecurityError" ? "denied" : name === "NotFoundError" ? "no-device" : "error");
      opening.current = false;
      setPhase("idle");
      return;
    }
    opening.current = false;
    stream.current = media;
    if (stopRequested.current) {
      teardown();
      setPhase("idle");
      if (!discard.current) options?.onSilence?.();
      return;
    }
    setIssue(null);
    const mimeType = pickMime();
    let rec: MediaRecorder;
    try {
      rec = new MediaRecorder(media, mimeType ? { mimeType } : undefined);
    } catch {
      teardown();
      reportIssue("error");
      setPhase("idle");
      return;
    }
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => {
      if (e.data.size) chunks.push(e.data);
    };
    const finish = () => {
      rec.ondataavailable = null;
      rec.onstop = null;
      rec.onerror = null;
      teardown();
      recorder.current = null;
      setPhase("idle");
      setElapsed(0);
    };
    const fail = () => {
      finish();
      reportIssue("error");
    };
    rec.onerror = fail;
    rec.onstop = () => {
      finish();
      if (discard.current) return;
      const blob = new Blob(chunks, { type: rec.mimeType || mimeType || "audio/webm" });
      if (blob.size) onBlobRef.current(blob);
      else if (options?.onSilence) options.onSilence();
      else reportIssue("error");
    };
    recorder.current = rec;

    let analyser: AnalyserNode | null = null;
    try {
      const audioCtx = new AudioContext();
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 512;
      audioCtx.createMediaStreamSource(media).connect(analyser);
      ctx.current = audioCtx;
    } catch {
      analyser = null;
    }
    const buf = new Uint8Array(analyser?.fftSize ?? 0);
    let voicedFrames = 0;
    let lastVoice = 0;
    const tick = () => {
      const ms = performance.now() - startedAt.current;
      if (analyser) {
        analyser.getByteTimeDomainData(buf);
        let sum = 0;
        for (const v of buf) sum += ((v - 128) / 128) ** 2;
        const loudness = Math.min(1, Math.sqrt(sum / buf.length) * 4);
        setLevel(loudness);
        if (loudness >= 0.075) {
          voicedFrames++;
          lastVoice = ms;
        }
      }
      setElapsed(ms);
      if (options?.autoStop && analyser && voicedFrames >= 4 && ms > (options.pauseMs ?? 1050) && ms - lastVoice > (options.pauseMs ?? 1050)) {
        stop();
      } else if (options?.autoStop && analyser && voicedFrames < 4 && ms > 6500) {
        cancel();
        options.onSilence?.();
      } else if (ms > (options?.maxMs ?? MAX_MS)) stop();
      else raf.current = requestAnimationFrame(tick);
    };
    startedAt.current = performance.now();
    try {
      rec.start();
    } catch {
      fail();
      return;
    }
    setPhase("recording");
    raf.current = requestAnimationFrame(tick);
  }, [cancel, stop, teardown]);

  useEffect(
    () => () => {
      cancel();
      teardown();
    },
    [cancel, teardown],
  );

  return { phase, issue, elapsed, level, start, stop, cancel };
}
