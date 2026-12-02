import { notFound } from "next/navigation";
import { EngineView } from "./engine-view";

const KEYS = ["core", "business", "software", "intelligence", "cyber", "simulation", "opportunity"];

export function generateStaticParams() {
  return KEYS.map((key) => ({ key }));
}

export default async function Page({ params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  if (!KEYS.includes(key)) notFound();
  return <EngineView engineKey={key} />;
}
