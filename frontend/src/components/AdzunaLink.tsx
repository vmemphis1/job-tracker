const domains = ["com.au", "co.nz", "com", "co.uk", "ca", "in", "de", "fr", "nl"];

export function AdzunaLink({ link }: { link: string }) {
  let host = "www.adzuna.com.au";
  try {
    const advertised = new URL(link).hostname;
    if (domains.some((suffix) => advertised === "www.adzuna." + suffix)) host = advertised;
  } catch { /* Use the Australian website for incomplete imported links. */ }
  return (
    <a href={"https://" + host} className="inline-block min-h-[23px] min-w-[116px] text-base font-semibold text-blue-700"
      target="_blank" rel="noreferrer">Adzuna</a>
  );
}
