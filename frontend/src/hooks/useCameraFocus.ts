import { useEffect, useRef, useState } from "react";

export type ConcentrationState = "FOCUSED" | "DRIFTING" | "DISTRACTED" | "ABSENT";

interface CameraFocusResult {
  concentrationState: ConcentrationState;
  distractionStreakMs: number;
  cameraActive: boolean;
  cameraError: string | null;
  videoRef: React.RefObject<HTMLVideoElement | null>;
}

interface FaceDetectorLike {
  detect(input: HTMLVideoElement): Promise<Array<{ boundingBox?: DOMRectReadOnly }>>;
}

export function useCameraFocus(enabled: boolean): CameraFocusResult {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [concentrationState, setConcentrationState] = useState<ConcentrationState>("FOCUSED");
  const [distractionStreakMs, setDistractionStreakMs] = useState(0);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) {
      setCameraActive(false);
      setConcentrationState("FOCUSED");
      setDistractionStreakMs(0);
      return;
    }

    let cancelled = false;
    let stream: MediaStream | null = null;
    let intervalId: number | null = null;
    let streakMs = 0;

    async function start() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 }, audio: false });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
        setCameraActive(true);
        setCameraError(null);

        const FaceDetCtor = (window as unknown as { FaceDetector?: new () => FaceDetectorLike }).FaceDetector;
        const detector = FaceDetCtor ? new FaceDetCtor() : null;
        const canvas = document.createElement("canvas");
        canvas.width = 64;
        canvas.height = 48;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        let prevCenterLuma = -1;

        intervalId = window.setInterval(async () => {
          const vid = videoRef.current;
          if (!vid || vid.readyState < 2) return;

          let nextState: ConcentrationState = "FOCUSED";
          if (detector) {
            try {
              const faces = await detector.detect(vid);
              if (faces.length === 0) {
                nextState = "ABSENT";
              } else {
                const box = faces[0].boundingBox;
                if (box && vid.videoWidth > 0) {
                  const cx = (box.x + box.width / 2) / vid.videoWidth;
                  if (cx < 0.22 || cx > 0.78) nextState = "DISTRACTED";
                  else if (cx < 0.30 || cx > 0.70) nextState = "DRIFTING";
                }
              }
            } catch {
              nextState = "FOCUSED";
            }
          } else if (ctx) {
            // Lightweight local luma presence heuristic when FaceDetector API is unavailable
            ctx.drawImage(vid, 0, 0, 64, 48);
            const data = ctx.getImageData(16, 12, 32, 24).data;
            let sum = 0;
            for (let i = 0; i < data.length; i += 4) {
              sum += (data[i] + data[i + 1] + data[i + 2]) / 3;
            }
            const avg = sum / (data.length / 4);
            if (avg < 12) {
              nextState = "ABSENT";
            } else if (prevCenterLuma >= 0 && Math.abs(avg - prevCenterLuma) > 38) {
              nextState = "DRIFTING";
            }
            prevCenterLuma = avg;
          }

          if (nextState === "DISTRACTED" || nextState === "ABSENT") {
            streakMs += 1500;
          } else if (nextState === "DRIFTING") {
            streakMs += 750;
          } else {
            streakMs = 0;
          }

          setConcentrationState(nextState);
          setDistractionStreakMs(streakMs);
        }, 1500);
      } catch (err) {
        setCameraError((err as Error).message || "Camera permission denied");
        setCameraActive(false);
      }
    }

    start();
    return () => {
      cancelled = true;
      if (intervalId) window.clearInterval(intervalId);
      if (stream) stream.getTracks().forEach((t) => t.stop());
    };
  }, [enabled]);

  return { concentrationState, distractionStreakMs, cameraActive, cameraError, videoRef };
}
