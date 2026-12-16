// Shrinks a photo in the browser before upload: photos live in the database,
// so we keep them small (the server accepts up to 1 MB).
// Re-encoding through a canvas also drops EXIF, including the GPS location.
const MAX_SIDE = 1280;
const MAX_BYTES = 1_000_000;

export class PhotoError extends Error {}

export async function compressPhoto(file: File): Promise<Blob> {
  if (!file.type.startsWith("image/")) {
    throw new PhotoError("Это не картинка: выберите JPG, PNG или WebP");
  }
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new PhotoError(
      "Браузер не смог открыть фото. Попробуйте JPG или PNG",
    );
  }
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new PhotoError("Браузер не смог обработать фото");
  ctx.fillStyle = "#fff"; // transparent PNG areas would turn black in JPEG
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  for (const quality of [0.82, 0.7, 0.55]) {
    const blob = await new Promise<Blob | null>((done) =>
      canvas.toBlob(done, "image/jpeg", quality),
    );
    if (blob && blob.size <= MAX_BYTES) return blob;
  }
  throw new PhotoError("Фото слишком большое даже после сжатия");
}
