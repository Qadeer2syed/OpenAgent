import { ScenarioEditor } from "@/components/scenario/ScenarioEditor";

interface ScenarioPageProps {
  params: Promise<{ name: string }>;
}

export default async function ScenarioPage({ params }: ScenarioPageProps) {
  const { name } = await params;
  const slug = decodeURIComponent(name);
  return <ScenarioEditor slug={slug} />;
}
