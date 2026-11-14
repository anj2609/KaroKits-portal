"use client";
import { useParams } from "next/navigation";
import Report from "@/components/Report";

export default function CampaignReportPage() {
  const { id, campaignId } = useParams<{ id: string; campaignId: string }>();
  return <Report brandId={id} campaignId={campaignId} />;
}
