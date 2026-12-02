import { useCallback, useState } from "react";

interface SpeechRecognitionInstance {
  lang: string;
  interimResults: boolean;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

export function useVoiceTutor(token: string | null, courseId: string | null) {
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  const speakText = useCallback(
    async (text: string, voiceProfileId?: string | null) => {
      if (!text.trim() || !token) return;
      setSpeaking(true);
      try {
        const resp = await fetch("/api/voice/synthesize", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ text, course_id: courseId, voice_profile_id: voiceProfileId || null }),
        });
        const providerUsed = resp.headers.get("X-Voice-Provider") || "browser";
        if (resp.ok && providerUsed !== "browser") {
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          audio.onended = () => {
            URL.revokeObjectURL(url);
            setSpeaking(false);
          };
          await audio.play();
          return;
        }
      } catch {
        // Fallback cleanly to browser speech synthesis
      }

      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.onend = () => setSpeaking(false);
        utter.onerror = () => setSpeaking(false);
        window.speechSynthesis.speak(utter);
      } else {
        setSpeaking(false);
      }
    },
    [token, courseId]
  );

  const startListening = useCallback((onTranscript: (text: string) => void) => {
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const Ctor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Ctor) return;

    const rec = new Ctor();
    rec.lang = "en-US";
    rec.interimResults = false;
    setListening(true);
    rec.onresult = (ev) => {
      const t = ev.results?.[0]?.[0]?.transcript;
      if (t) onTranscript(t);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  }, []);

  return { listening, speaking, speakText, startListening };
}
