import React, { useEffect, useRef, useState } from 'react';
import { Loader2, Mic, Square } from 'lucide-react';
import { apiUrl } from '../api';

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  0: SpeechRecognitionAlternativeLike;
  isFinal: boolean;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

let activeStopCallback: (() => void) | null = null;
let cachedServerTranscribeReady: boolean | null = null;
let transcribeStatusPromise: Promise<boolean> | null = null;

function ensureTranscribeStatus(): Promise<boolean> {
  if (cachedServerTranscribeReady !== null) {
    return Promise.resolve(cachedServerTranscribeReady);
  }
  if (!transcribeStatusPromise) {
    transcribeStatusPromise = fetch(apiUrl('/api/transcribe/status'))
      .then((res) => (res.ok ? res.json() : { configured: false }))
      .then((data) => {
        cachedServerTranscribeReady = Boolean(data?.configured);
        return cachedServerTranscribeReady;
      })
      .catch(() => {
        cachedServerTranscribeReady = false;
        return false;
      });
  }
  return transcribeStatusPromise;
}

const NUMBER_WORDS: Record<string, string> = {
  zero: '0',
  one: '1',
  two: '2',
  to: '2',
  too: '2',
  three: '3',
  four: '4',
  for: '4',
  five: '5',
  six: '6',
  seven: '7',
  eight: '8',
  nine: '9',
  ten: '10',
  eleven: '11',
  twelve: '12',
  thirteen: '13',
  fourteen: '14',
  fifteen: '15',
  sixteen: '16',
  seventeen: '17',
  eighteen: '18',
  nineteen: '19',
  twenty: '20',
};

function formatTranscript(raw: string, mode: 'text' | 'append' | 'number' | 'code'): string {
  const cleaned = raw
    .trim()
    .replace(/^["'`]+|["'`]+$/g, '')
    .replace(/[.?!]+$/, '')
    .trim();
  if (!cleaned) return '';

  if (mode === 'number') {
    const digitsMatch = cleaned.match(/\d+/);
    if (digitsMatch) return digitsMatch[0];
    const lower = cleaned.toLowerCase();
    for (const [word, num] of Object.entries(NUMBER_WORDS)) {
      if (new RegExp(`\\b${word}\\b`, 'i').test(lower)) return num;
    }
    return '';
  }

  if (mode === 'code') {
    return cleaned.replace(/[^a-zA-Z0-9_-]/g, '').toUpperCase();
  }

  return cleaned;
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = typeof reader.result === 'string' ? reader.result : '';
      const commaIdx = result.indexOf(',');
      resolve(commaIdx >= 0 ? result.slice(commaIdx + 1) : result);
    };
    reader.onerror = () => reject(new Error('Failed to read recorded audio.'));
    reader.readAsDataURL(blob);
  });
}

function pickSupportedAudioMime(): string {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
    'audio/ogg',
  ];
  for (const type of candidates) {
    if (MediaRecorder.isTypeSupported(type)) return type;
  }
  return '';
}

export interface VoiceInputProps
  extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'onChange' | 'value'> {
  value: string | number;
  onChangeValue: (nextValue: string) => void;
  voiceMode?: 'text' | 'append' | 'number' | 'code';
  wrapperClassName?: string;
}

export const VoiceInput: React.FC<VoiceInputProps> = ({
  value,
  onChangeValue,
  voiceMode = 'text',
  wrapperClassName = '',
  className = '',
  disabled,
  ...rest
}) => {
  const [listening, setListening] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [notice, setNotice] = useState('');

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const silenceRafRef = useRef<number | null>(null);
  const maxTimerRef = useRef<number | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const noticeTimerRef = useRef<number | null>(null);
  const cancelledRef = useRef(false);

  const valueRef = useRef(value);
  valueRef.current = value;

  const showNotice = (msg: string) => {
    setNotice(msg);
    if (noticeTimerRef.current) {
      window.clearTimeout(noticeTimerRef.current);
    }
    noticeTimerRef.current = window.setTimeout(() => setNotice(''), 5000);
  };

  const applyTranscript = (rawText: string) => {
    const formatted = formatTranscript(rawText, voiceMode);
    if (!formatted) {
      showNotice('Could not catch speech clearly. Please speak closer to the mic or type via keyboard.');
      return;
    }
    if (voiceMode === 'append') {
      const cur = String(valueRef.current || '').trim();
      onChangeValue(cur ? `${cur}, ${formatted}` : formatted);
    } else {
      onChangeValue(formatted);
    }
  };

  const cleanupMediaResources = () => {
    if (silenceRafRef.current !== null) {
      window.cancelAnimationFrame(silenceRafRef.current);
      silenceRafRef.current = null;
    }
    if (maxTimerRef.current !== null) {
      window.clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const stopRecordingOrSpeech = (cancel = false) => {
    cancelledRef.current = cancel;
    if (recognitionRef.current) {
      try {
        if (cancel) recognitionRef.current.abort();
        else recognitionRef.current.stop();
      } catch {
        // ignore stop errors
      }
      recognitionRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop();
      } catch {
        cleanupMediaResources();
      }
      if (cancel) {
        cleanupMediaResources();
      }
    } else {
      cleanupMediaResources();
    }
    setListening(false);
    if (activeStopCallback) {
      activeStopCallback = null;
    }
  };

  useEffect(() => {
    void ensureTranscribeStatus();
    return () => {
      if (noticeTimerRef.current) window.clearTimeout(noticeTimerRef.current);
      stopRecordingOrSpeech(true);
    };
  }, []);

  const startBrowserSpeechFallback = (): boolean => {
    const w = window as unknown as {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRec) return false;

    try {
      const rec = new SpeechRec();
      rec.lang = 'en-US';
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.continuous = false;

      rec.onresult = (event: SpeechRecognitionEventLike) => {
        const lastIdx = event.results.length - 1;
        const transcript = lastIdx >= 0 ? event.results[lastIdx]?.[0]?.transcript || '' : '';
        applyTranscript(transcript);
      };

      rec.onerror = (event: SpeechRecognitionErrorEventLike) => {
        setListening(false);
        recognitionRef.current = null;
        activeStopCallback = null;
        if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
          showNotice('Microphone access is blocked. Allow mic permission in your browser bar and reload.');
        } else if (event.error === 'no-speech') {
          showNotice('No speech detected. Click the mic and speak clearly.');
        } else if (event.error !== 'aborted') {
          showNotice('Speech recognition unavailable. Please type using keyboard.');
        }
      };

      rec.onend = () => {
        setListening(false);
        recognitionRef.current = null;
        activeStopCallback = null;
      };

      recognitionRef.current = rec;
      activeStopCallback = () => stopRecordingOrSpeech(true);
      setNotice('');
      setListening(true);
      rec.start();
      return true;
    } catch {
      return false;
    }
  };

  const toggleMic = async () => {
    if (disabled || transcribing) return;

    if (listening) {
      stopRecordingOrSpeech(false);
      return;
    }

    if (activeStopCallback) {
      activeStopCallback();
      activeStopCallback = null;
    }

    setNotice('');
    cancelledRef.current = false;

    const serverTranscribeReady = cachedServerTranscribeReady ?? true;

    const canRecord =
      typeof navigator !== 'undefined' &&
      Boolean(navigator.mediaDevices?.getUserMedia) &&
      typeof MediaRecorder !== 'undefined';

    if (!canRecord || !serverTranscribeReady) {
      if (startBrowserSpeechFallback()) {
        return;
      }
      showNotice(
        !canRecord
          ? 'Microphone input is not supported in this browser. Please type using your keyboard.'
          : 'Speech transcription API key is not configured in Settings > Secrets. Please type using your keyboard.'
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const preferredMime = pickSupportedAudioMime();
      const recorder = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (ev: BlobEvent) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      recorder.onerror = () => {
        cleanupMediaResources();
        setListening(false);
        activeStopCallback = null;
        showNotice('Microphone recording error. Please check your mic device or type via keyboard.');
      };

      recorder.onstop = async () => {
        const mime = recorder.mimeType || preferredMime || 'audio/webm';
        cleanupMediaResources();
        setListening(false);
        mediaRecorderRef.current = null;
        activeStopCallback = null;

        if (cancelledRef.current) return;

        const blob = new Blob(chunks, { type: mime });
        if (blob.size < 350) {
          showNotice('Recording too short. Tap the mic, speak clearly, then tap stop.');
          return;
        }

        setTranscribing(true);
        try {
          const audioBase64 = await blobToBase64(blob);
          const res = await fetch(apiUrl('/api/transcribe'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ audioBase64, mimeType: mime, voiceMode }),
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) {
            showNotice(data?.error || 'Could not transcribe audio. Please try again or type.');
            return;
          }
          applyTranscript(data?.text || '');
        } catch {
          showNotice('Unable to send audio for transcription. Please try again.');
        } finally {
          setTranscribing(false);
        }
      };

      activeStopCallback = () => stopRecordingOrSpeech(true);
      setListening(true);
      recorder.start(250);

      // Auto-stop shortly after user finishes speaking (only once speech is detected)
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        try {
          const ctx = new AudioCtx();
          if (ctx.state === 'suspended') {
            void ctx.resume().catch(() => {});
          }
          audioCtxRef.current = ctx;
          const source = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 1024;
          source.connect(analyser);
          const buf = new Uint8Array(analyser.fftSize);
          const startedAt = performance.now();
          let speechDetected = false;
          let lastLoudAt = startedAt;

          const monitor = () => {
            if (
              cancelledRef.current ||
              !mediaRecorderRef.current ||
              mediaRecorderRef.current.state !== 'recording'
            ) {
              return;
            }
            analyser.getByteTimeDomainData(buf);
            let sumSq = 0;
            for (let i = 0; i < buf.length; i++) {
              const v = (buf[i] - 128) / 128;
              sumSq += v * v;
            }
            const rms = Math.sqrt(sumSq / buf.length);
            const now = performance.now();
            if (rms > 0.012) {
              speechDetected = true;
              lastLoudAt = now;
            } else if (speechDetected && now - startedAt > 1000 && now - lastLoudAt > 1500) {
              stopRecordingOrSpeech(false);
              return;
            }
            silenceRafRef.current = window.requestAnimationFrame(monitor);
          };
          silenceRafRef.current = window.requestAnimationFrame(monitor);
        } catch {
          // AudioContext optional; manual Stop and 15s max cap still work cleanly
        }
      }

      maxTimerRef.current = window.setTimeout(() => {
        stopRecordingOrSpeech(false);
      }, 15000);
    } catch (err) {
      cleanupMediaResources();
      setListening(false);
      activeStopCallback = null;
      const errName = err instanceof DOMException ? err.name : '';
      if (errName === 'NotAllowedError' || errName === 'PermissionDeniedError') {
        showNotice('Microphone access denied. Allow mic permission in your browser site settings and reload.');
      } else if (errName === 'NotFoundError' || errName === 'DevicesNotFoundError') {
        showNotice('No microphone hardware was detected on this device.');
      } else {
        showNotice('Unable to access microphone. Please check permissions or type via keyboard.');
      }
    }
  };

  const isNumber = rest.type === 'number';

  return (
    <div className={wrapperClassName}>
      <div className="relative">
        <input
          {...rest}
          value={value}
          disabled={disabled}
          onChange={(e) => onChangeValue(e.target.value)}
          className={`${className} ${isNumber ? '!pr-12' : '!pr-10'} ${
            listening ? 'ring-2 ring-rose-500 border-rose-500 dark:border-rose-500' : ''
          }`}
        />
        <button
          type="button"
          disabled={disabled || transcribing}
          onClick={toggleMic}
          title={
            transcribing
              ? 'Transcribing speech...'
              : listening
              ? 'Stop recording'
              : 'Enter using microphone'
          }
          aria-label={
            transcribing
              ? 'Transcribing speech'
              : listening
              ? 'Stop voice recording'
              : 'Enter using microphone'
          }
          className={`no-print absolute z-10 ${
            isNumber ? 'right-7' : 'right-2'
          } top-1/2 -translate-y-1/2 p-1 rounded-md transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed ${
            listening
              ? 'bg-rose-100 dark:bg-rose-950 text-rose-600 dark:text-rose-400 animate-pulse'
              : transcribing
              ? 'text-blue-600 dark:text-blue-400'
              : 'text-slate-400 hover:text-blue-600 dark:text-slate-500 dark:hover:text-blue-400 hover:bg-slate-100 dark:hover:bg-slate-800'
          }`}
        >
          {transcribing ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : listening ? (
            <Square className="w-3 h-3 fill-current" />
          ) : (
            <Mic className="w-3.5 h-3.5" />
          )}
        </button>
      </div>
      {listening && (
        <div className="no-print mt-1 text-[11px] font-medium text-rose-600 dark:text-rose-400">
          Listening... speak clearly (click stop when done)
        </div>
      )}
      {transcribing && (
        <div className="no-print mt-1 text-[11px] font-medium text-blue-600 dark:text-blue-400">
          Converting speech to text...
        </div>
      )}
      {notice && !listening && !transcribing && (
        <div className="no-print mt-1 text-[11px] font-medium text-amber-700 dark:text-amber-400">
          {notice}
        </div>
      )}
    </div>
  );
};
