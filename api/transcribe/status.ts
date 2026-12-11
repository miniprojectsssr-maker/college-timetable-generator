export function GET(): Response {
  return Response.json({ configured: Boolean((process.env.GEMINI_API_KEY || '').trim()) }, { status: 200 });
}
