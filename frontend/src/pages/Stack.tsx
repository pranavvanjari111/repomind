import { useAnalysis } from "../components/layout/ProjectLayout";
import { Muted, PageTitle, Panel } from "../components/common/ui";

const GROUPS = ["Programming languages", "Frontend", "Backend", "Database", "Frameworks", "Libraries", "Development tools"];

export default function Stack() {
  const { result: { scan } } = useAnalysis();
  const groups = GROUPS.map((g) => [g, scan.technologies.filter((t) => t.group === g)] as const).filter(([, items]) => items.length);
  return (
    <>
      <PageTitle title="Technology stack">Only technologies with evidence in the project are listed: a declared dependency, an import or a known file.</PageTitle>
      {groups.length === 0 && <Muted>No known technologies were detected.</Muted>}
      {groups.map(([group, items]) => (
        <Panel key={group} title={group === "Frameworks" ? "Other frameworks" : group}>
          <dl className="grid gap-x-6 gap-y-2.5 text-sm sm:grid-cols-[14rem_1fr]">
            {items.map((t) => (
              <div key={t.name} className="contents"><dt className="break-words font-medium">{t.name}</dt><dd className="mb-1 break-words font-mono text-xs leading-5 text-muted sm:mb-0">{t.evidence.join(", ")}</dd></div>
            ))}
          </dl>
        </Panel>
      ))}
    </>
  );
}
