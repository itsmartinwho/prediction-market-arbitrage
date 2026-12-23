/** One size for every place a picture is shown, so each is only made once. */
export const small = (url: string) => `/_next/image?url=${encodeURIComponent(url)}&w=256&q=75`;
