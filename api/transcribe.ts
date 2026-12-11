import { GoogleGenAI } from '@google/genai';

export async function POST(request: Request): Promise<Response> {
  const apiKey = (process.env.GEMINI_API_KEY || '').trim();
  if (!apiKey) {
    return Response.json(
      {
        error: 'Server transcription API key is not configured in environment variables.',
        fallback_speech: true,
      },
      { status: 503 }
    );
  }

  let body: Record<string, unknown>;
  try {
    body = (await request.json()) as Record<string, unknown>;
  } catch {
    return Response.json({ error: 'Invalid JSON request body.' }, { status: 400 });
  }

  const audioBase64 = typeof body.audioBase64 === 'string' ? body.audioBase64.trim() : '';
  if (!audioBase64) {
    return Response.json({ error: 'No recorded audio was received.' }, { status: 400 });
  }

  const rawMime = typeof body.mimeType === 'string' ? body.mimeType : 'audio/webm';
  const mimeType = rawMime.split(';')[0].trim() || 'audio/webm';
  const voiceMode = typeof body.voiceMode === 'string' ? body.voiceMode : 'text';
  const hint =
    voiceMode === 'number'
      ? 'The user is dictating a number for a form field. Output only the spoken number or text cleanly.'
      : voiceMode === 'code'
      ? 'The user is dictating a short code or section identifier (like CS301, FAC101, or A). Output only the spoken identifier.'
      : 'Transcribe the user speech verbatim into clean plain text suitable for a college timetable form input. Return only the spoken words without quotes or extra commentary.';

  try {
    const client = new GoogleGenAI({ apiKey });
    const response = await client.models.generateContent({
      model: 'gemini-3.5-transcribe',
      contents: {
        parts: [
          {
            inlineData: {
              mimeType,
              data: audioBase64,
            },
          },
          { text: hint },
        ],
      },
    });
    const text = (response.text ?? '').trim();
    return Response.json({ text }, { status: 200 });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Audio transcription failed.';
    return Response.json({ error: message }, { status: 502 });
  }
}
