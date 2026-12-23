"use client";
import { useState } from "react";
import { topicOf } from "@/lib/names";
import { small } from "@/lib/pictures";
import { TopicIcon } from "./Icons";

/** Who or what a bet is about: the exchange's own picture in the page's ink,
 *  in colour when it is the one being looked at, or a drawing of its subject. */
export function Face({ src, about, size = 40, lit }: { src?: string; about: string; size?: number; lit?: boolean }) {
  const [failed, setFailed] = useState<[string, number]>(["", 0]);
  const tries = failed[0] === src ? failed[1] : 0;
  return (
    <span className={`face-of${lit ? " lit" : ""}`} style={{ width: size, height: size }} aria-hidden>
      {src && tries < 2
        // eslint-disable-next-line @next/next/no-img-element -- falls back to the original when the free quota is spent
        ? <img src={tries ? src : small(src)} alt="" width={size} height={size} loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={() => setFailed([src, tries + 1])} />
        : <TopicIcon topic={topicOf(about)} size={Math.round(size * 0.55)} />}
    </span>
  );
}
