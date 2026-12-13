import type { Lang } from "./settlementApi";

const encoder = new TextEncoder();
const width = 595;
const height = 842;
const margin = 42;
const lineHeight = 21;

function encodePdf(images: Uint8Array[], imageWidth: number, imageHeight: number): Blob {
  const chunks: Uint8Array[] = [];
  const offsets = [0];
  let size = 0;
  function write(chunk: string | Uint8Array) {
    const bytes = typeof chunk === "string" ? encoder.encode(chunk) : chunk;
    chunks.push(bytes);
    size += bytes.length;
  }
  function object(id: number, ...contents: (string | Uint8Array)[]) {
    offsets[id] = size;
    write(`${id} 0 obj\n`);
    contents.forEach(write);
    write("\nendobj\n");
  }

  write("%PDF-1.4\n");
  object(1, "<< /Type /Catalog /Pages 2 0 R >>");
  const pages = images.map((_, index) => 3 + index * 3);
  object(2, `<< /Type /Pages /Count ${pages.length} /Kids [${pages.map(id => `${id} 0 R`).join(" ")}] >>`);
  images.forEach((image, index) => {
    const page = pages[index];
    const draw = `q\n${width} 0 0 ${height} 0 0 cm\n/Statement Do\nQ\n`;
    object(page, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${width} ${height}] /Resources << /XObject << /Statement ${page + 1} 0 R >> >> /Contents ${page + 2} 0 R >>`);
    object(page + 1, `<< /Type /XObject /Subtype /Image /Width ${imageWidth} /Height ${imageHeight} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${image.length} >>\nstream\n`, image, "\nendstream");
    object(page + 2, `<< /Length ${encoder.encode(draw).length} >>\nstream\n${draw}endstream`);
  });
  const xref = size;
  write(`xref\n0 ${offsets.length}\n0000000000 65535 f \n`);
  for (const offset of offsets.slice(1)) write(`${String(offset).padStart(10, "0")} 00000 n \n`);
  write(`trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.length;
  }
  return new Blob([bytes], { type: "application/pdf" });
}

function wrap(context: CanvasRenderingContext2D, line: string): string[] {
  const lines: string[] = [];
  let current = "";
  for (const word of line.split(/\s+/)) {
    const next = current ? `${current} ${word}` : word;
    if (current && context.measureText(next).width > width - margin * 2) {
      lines.push(current);
      current = word;
    } else current = next;
  }
  lines.push(current);
  return lines;
}

export async function statementPdf(statement: string, lang: Lang): Promise<Blob> {
  const font = { te: '"Noto Sans Telugu"', hi: '"Mukta"', en: "Arial" }[lang];
  await document.fonts.load(`15px ${font}`, statement);
  const canvas = document.createElement("canvas");
  canvas.width = width * 2;
  canvas.height = height * 2;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("PDF rendering is unavailable");
  context.scale(2, 2);
  context.font = `15px ${font}, sans-serif`;
  context.textBaseline = "top";
  const lines = statement.split("\n").flatMap(line => wrap(context, line));
  const linesPerPage = Math.floor((height - margin * 2) / lineHeight);
  const images: Uint8Array[] = [];
  for (let first = 0; first < lines.length; first += linesPerPage) {
    context.fillStyle = "#fff";
    context.fillRect(0, 0, width, height);
    context.fillStyle = "#182820";
    lines.slice(first, first + linesPerPage).forEach((line, index) => {
      context.fillText(line, margin, margin + index * lineHeight);
    });
    const scaled = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, "image/jpeg", 0.96));
    if (!scaled) throw new Error("PDF page rendering failed");
    images.push(new Uint8Array(await scaled.arrayBuffer()));
  }
  return encodePdf(images, canvas.width, canvas.height);
}
