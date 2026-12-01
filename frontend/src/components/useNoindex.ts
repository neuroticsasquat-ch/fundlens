import { useEffect } from "react";

/**
 * Adds `<meta name="robots" content="noindex">` while the page is mounted, for a crawler that
 * reads the rendered page. The HTTP header (`public/_headers`) is the one most crawlers read;
 * this covers one that renders the SPA instead (ADR-0013).
 */
export function useNoindex() {
  useEffect(() => {
    const meta = document.createElement("meta");
    meta.name = "robots";
    meta.content = "noindex";
    document.head.append(meta);
    return () => meta.remove();
  }, []);
}
