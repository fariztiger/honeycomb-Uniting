export interface Preset {
  id: string;
  label: string;
  description: string;
  tool: string;
  profile?: string;
  implemented: boolean;
  missing?: string;
}

/** Dashboard quick actions. Only presets backed by a working wrapper can be launched. */
export const PRESETS: Preset[] = [
  {
    id: "quick-recon",
    label: "Quick Recon",
    description: "Subfinder → Httpx",
    tool: "subfinder",
    implemented: false,
    missing: "Subfinder and Httpx wrappers",
  },
  {
    id: "full-port",
    label: "Full Port Scan",
    description: "Nmap top 1000 ports with service detection",
    tool: "nmap",
    profile: "top1000",
    implemented: true,
  },
  {
    id: "nuclei-default",
    label: "Nuclei Default Scan",
    description: "Nuclei with default templates",
    tool: "nuclei",
    implemented: false,
    missing: "Nuclei wrapper",
  },
  {
    id: "wayback",
    label: "Wayback Harvest",
    description: "Gau / Waybackurls URL collection",
    tool: "gau",
    implemented: false,
    missing: "Gau and Waybackurls wrappers",
  },
];
