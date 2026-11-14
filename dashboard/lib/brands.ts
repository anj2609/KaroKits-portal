// Words for brands, their checklists and the asset type catalogue, shared by the Brands and Asset types screens.
export const LABEL_NAMES: Record<string, string> = {
  drink: "Drink", food: "Food", snack: "Snack", sports_gear: "Sports gear", device: "Device",
  product: "Product", banner: "Banner", poster: "Poster",
};
export const labelName = (l: string) => LABEL_NAMES[l] ?? l;
export const industryName = (i: string) => i.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

export type Kind = {
  key: string; name: string; width: number; height: number; size: string; shape: "round" | "outline" | "rect"; transparent: boolean;
  role: string; universal: boolean; category: string | null; max_variants: number; hint: string | null; is_active: boolean; slots?: number;
};
export type Industry = { industry: string; name: string; asset_kinds: string[]; themes: string[]; sensitive: boolean };

export const SHAPE_NAMES: Record<string, string> = { round: "round", outline: "its own outline", rect: "full rectangle" };
export const ROLE_NAMES: Record<string, string> = {
  play_piece: "Play piece", reward: "Reward", power_up: "Power-up", equipment: "Equipment", prop: "Prop", surface: "Surface",
};
export const kindRule = (k: Kind) =>
  `${k.width}×${k.height} · ${SHAPE_NAMES[k.shape]} · ${k.transparent ? "transparent background" : "no transparency"}`;
export const PARTS: Record<string, string> = {
  left_half: "left half", right_half: "right half", cracked: "cracked", striped: "striped", wrapped: "wrapped",
};

export const BOX_STATUS: Record<string, { label: string; tone: string }> = {
  missing: { label: "Missing", tone: "inactive" },
  uploaded: { label: "Uploaded", tone: "pending" },
  approved: { label: "Done", tone: "active" },
  problem: { label: "Problem", tone: "rejected" },
};
export const ROW_STATUS: Record<string, { label: string; tone: string }> = {
  done: { label: "Done", tone: "active" },
  partial: { label: "Partly done", tone: "scheduled" },
  missing: { label: "Missing", tone: "inactive" },
  problem: { label: "Problem", tone: "rejected" },
};
export const SLOT_STATUS: Record<string, { label: string; tone: string }> = {
  will_fill: { label: "Will show", tone: "active" },
  will_replace: { label: "Replaces current ad", tone: "scheduled" },
  no_picture: { label: "Stays as is", tone: "inactive" },
  excluded: { label: "Excluded game", tone: "inactive" },
};
