export type Photo = { jpeg: Uint8Array; width: number; height: number };

export const MAX_PHOTOS = 10;
const LONGEST_SIDE = 2200;
const PAGE_WIDTH = 595;

/**
 * Redesenha a foto antes de enviar. Só os pontos da imagem seguem: local, aparelho e data que a
 * câmera grava no arquivo ficam no telefone.
 */
export async function readPhoto(file: Blob): Promise<Photo> {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, LONGEST_SIDE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const context = canvas.getContext("2d");
  if (!context) throw new Error("no_canvas");
  // JPEG não tem transparência: sem fundo branco, o que é transparente sairia preto.
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.8));
  if (!blob) throw new Error("no_image");
  return { jpeg: new Uint8Array(await blob.arrayBuffer()), width: canvas.width, height: canvas.height };
}

/** Um PDF com uma foto por página. */
export function photosToPdf(photos: Photo[]): Blob {
  const encoder = new TextEncoder();
  const parts: Uint8Array[] = [];
  const offsets: number[] = [];
  let size = 0;
  const add = (part: string | Uint8Array) => {
    const bytes = typeof part === "string" ? encoder.encode(part) : part;
    parts.push(bytes);
    size += bytes.length;
  };
  const object = (body: string, stream?: Uint8Array) => {
    offsets.push(size);
    add(`${offsets.length} 0 obj\n`);
    if (stream) {
      add(`<< ${body} /Length ${stream.length} >>\nstream\n`);
      add(stream);
      add("\nendstream");
    } else {
      add(`<< ${body} >>`);
    }
    add("\nendobj\n");
  };

  add("%PDF-1.4\n");
  object("/Type /Catalog /Pages 2 0 R");
  object(`/Type /Pages /Count ${photos.length} /Kids [${photos.map((_, index) => `${3 + index * 3} 0 R`).join(" ")}]`);
  photos.forEach((photo, index) => {
    const page = 3 + index * 3;
    const height = Math.round((PAGE_WIDTH * photo.height) / photo.width);
    object(
      `/Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_WIDTH} ${height}] /Contents ${page + 1} 0 R ` +
        `/Resources << /XObject << /Photo ${page + 2} 0 R >> >>`,
    );
    object("", encoder.encode(`q ${PAGE_WIDTH} 0 0 ${height} 0 0 cm /Photo Do Q`));
    object(
      `/Type /XObject /Subtype /Image /Width ${photo.width} /Height ${photo.height} ` +
        "/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode",
      photo.jpeg,
    );
  });
  const table = size;
  add(`xref\n0 ${offsets.length + 1}\n0000000000 65535 f \n`);
  offsets.forEach((offset) => add(`${String(offset).padStart(10, "0")} 00000 n \n`));
  add(`trailer\n<< /Size ${offsets.length + 1} /Root 1 0 R >>\nstartxref\n${table}\n%%EOF\n`);
  return new Blob(parts as BlobPart[], { type: "application/pdf" });
}
