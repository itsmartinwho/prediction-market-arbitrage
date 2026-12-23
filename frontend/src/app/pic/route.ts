import sharp from "sharp";
import { HOME } from "@/lib/pictures";

const SIDE = 256;
const none = (status: number) => new Response(null, { status, headers: { "Cache-Control": "public, max-age=300" } });

/** One of Polymarket's pictures, made small. Vercel's network keeps the answer,
 *  so each is only made once in a while. It fetches from nowhere else. */
export async function GET(request: Request) {
  const name = new URL(request.url).searchParams.get("of") ?? "";
  const from = URL.canParse(name, HOME) ? new URL(name, HOME) : null;
  if (!from?.href.startsWith(HOME) || from.search || !/\.(jpe?g|png|webp)$/i.test(from.pathname)) return none(400);
  try {
    const found = await fetch(from, { redirect: "error", signal: AbortSignal.timeout(8000) });
    if (!found.ok) return none(404);
    if (Number(found.headers.get("content-length")) > 20_000_000) return none(413);
    const made = await sharp(await found.arrayBuffer(), { limitInputPixels: 50_000_000 }).rotate().resize(SIDE, SIDE, { fit: "cover" }).webp({ quality: 78 }).toBuffer();
    return new Response(new Uint8Array(made), {
      headers: { "Content-Type": "image/webp", "Cache-Control": "public, max-age=604800, s-maxage=2678400", "X-Content-Type-Options": "nosniff" },
    });
  } catch {
    return none(502);
  }
}
