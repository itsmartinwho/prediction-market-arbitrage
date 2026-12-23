/** Where Polymarket keeps its pictures. */
export const HOME = "https://polymarket-upload.s3.us-east-2.amazonaws.com/";

/** The same picture made small, or the picture itself if it is from elsewhere. */
export const small = (url: string) => (url.startsWith(HOME) ? `/pic?of=${encodeURIComponent(url.slice(HOME.length))}` : url);
