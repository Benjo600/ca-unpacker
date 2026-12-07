export interface CustomerRelease {
  version: string;
  title: string;
  release_notes: string;
  installer_url: string;
  installer_sha256: string;
  installer_size: number;
}

const hosts = new Set(["github.com", "objects.githubusercontent.com", "github-releases.githubusercontent.com"]);

export function parseCustomerRelease(value: unknown): CustomerRelease | null {
  if (value === null) return null;
  if (!value || typeof value !== "object") throw new Error("Invalid Windows release.");
  const data = value as Record<string, unknown>;
  if (
    typeof data.version !== "string" || !/^\d+\.\d+\.\d+$/.test(data.version) ||
    typeof data.title !== "string" || !data.title.trim() ||
    typeof data.release_notes !== "string" ||
    typeof data.installer_url !== "string" ||
    typeof data.installer_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(data.installer_sha256) ||
    typeof data.installer_size !== "number" || !Number.isSafeInteger(data.installer_size) || data.installer_size <= 0
  ) throw new Error("Invalid Windows release.");
  const url = new URL(data.installer_url);
  if (url.protocol !== "https:" || url.username || url.password || url.port || !hosts.has(url.hostname)) {
    throw new Error("Invalid Windows installer link.");
  }
  return {
    version: data.version, title: data.title, release_notes: data.release_notes,
    installer_url: url.href, installer_sha256: data.installer_sha256, installer_size: data.installer_size,
  };
}

