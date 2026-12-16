import React from "react";

/** Renders the plain-text descriptions produced by the server ("## " headings, "• " bullets). Never injects HTML. */
export function Description({ text }: { text: string }) {
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];
  let para: string[] = [];

  const flushBullets = () => {
    if (bullets.length) {
      blocks.push(
        <ul key={`ul${blocks.length}`} className="my-2 list-disc space-y-1 pl-5 marker:text-slate-300">
          {bullets.map((b, i) => (
            <li key={i}>{b}</li>
          ))}
        </ul>
      );
      bullets = [];
    }
  };
  const flushPara = () => {
    if (para.length) {
      blocks.push(
        <p key={`p${blocks.length}`} className="my-2">
          {para.map((line, i) => (
            <React.Fragment key={i}>
              {i > 0 && <br />}
              {line}
            </React.Fragment>
          ))}
        </p>
      );
      para = [];
    }
  };

  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("## ")) {
      flushBullets();
      flushPara();
      blocks.push(
        <h3 key={`h${blocks.length}`} className="mb-1 mt-5 text-sm font-semibold text-slate-900 first:mt-0">
          {line.slice(3)}
        </h3>
      );
    } else if (line.startsWith("• ")) {
      flushPara();
      bullets.push(line.slice(2));
    } else if (!line) {
      flushBullets();
      flushPara();
    } else {
      flushBullets();
      para.push(line);
    }
  }
  flushBullets();
  flushPara();
  return <div className="text-sm leading-relaxed text-slate-700">{blocks}</div>;
}
