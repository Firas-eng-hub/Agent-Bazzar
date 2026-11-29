export const SHOPS: Record<string, string> = {
  techzone: "TechZone",
  medina: "Medina",
  premium: "Premium",
};

export const shopName = (id: string) => SHOPS[id] ?? id;
