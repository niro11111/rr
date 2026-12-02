import { notFound } from "next/navigation";
import { ProductLaunch } from "./product-launch";

const KEYS = ["revenue_detective", "tender_pilot", "site_proof", "contract_sentinel", "supply_sense", "knowhow_vault", "churn_rescue", "supply_shield", "claim_pilot", "local_empire"];

export function generateStaticParams() {
  return KEYS.map((key) => ({ key }));
}

export default async function Page({ params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  if (!KEYS.includes(key)) notFound();
  return <ProductLaunch productKey={key} />;
}
