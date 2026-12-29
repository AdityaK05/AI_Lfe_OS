"use client";

import { useResource } from "@/lib/hooks";
import DocumentUpload from "./DocumentUpload";
import { LastUpdated, ResourceView, Section } from "./ui";

export default function DocumentListWidget() {
  const documents = useResource("documents", (api) => api.documents(), 60000);

  return (
    <Section title="Documents" aside={<LastUpdated at={documents.updatedAt} />}>
      <DocumentUpload onUploadComplete={documents.reload} />
      <ResourceView
        resource={documents}
        isEmpty={(data) => data.documents.length === 0}
        empty="No documents yet. Upload one to use it with Context in Chat."
      >
        {(data) => (
          <ul className="rows border-y border-subtle">
            {data.documents.map((document) => (
              <li key={document.doc_id} className="py-2">
                <p className="text-sm">{document.title}</p>
                <p className="text-xs text-muted">
                  {document.chunks} {document.chunks === 1 ? "chunk" : "chunks"}
                </p>
              </li>
            ))}
          </ul>
        )}
      </ResourceView>
    </Section>
  );
}
