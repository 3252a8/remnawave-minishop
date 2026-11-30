export async function demoUploadedImage(
  options: RequestInit,
  maxPixels: number,
  maxEdge: number
): Promise<string> {
  const file = options.body instanceof FormData ? options.body.get("file") : null;
  if (!(file instanceof File) || file.size > 2 * 1024 * 1024)
    throw new Error("invalid_payment_icon");
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    if (image.naturalWidth * image.naturalHeight > maxPixels)
      throw new Error("invalid_payment_icon");
    const scale = Math.min(1, maxEdge / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext("2d");
    if (!context) throw new Error("invalid_payment_icon");
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/png");
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function demoPaymentIconUpload(options: RequestInit) {
  return { ok: true, icon_url: await demoUploadedImage(options, 8_000_000, 512) };
}
