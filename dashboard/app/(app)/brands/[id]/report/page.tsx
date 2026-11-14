"use client";
import { useParams } from "next/navigation";
import Report from "@/components/Report";

export default function BrandReportPage() {
  const { id } = useParams<{ id: string }>();
  return <Report brandId={id} />;
}
