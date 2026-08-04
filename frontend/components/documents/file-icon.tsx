import {
  FileIcon as FileGenericIcon,
  FileImageIcon,
  FileSpreadsheetIcon,
  FileTextIcon,
  type LucideIcon,
} from "lucide-react";

const EXT_ICON: Record<string, LucideIcon> = {
  pdf: FileTextIcon,
  doc: FileTextIcon,
  docx: FileTextIcon,
  txt: FileTextIcon,
  md: FileTextIcon,
  csv: FileSpreadsheetIcon,
  xls: FileSpreadsheetIcon,
  xlsx: FileSpreadsheetIcon,
  png: FileImageIcon,
  jpg: FileImageIcon,
  jpeg: FileImageIcon,
  gif: FileImageIcon,
  webp: FileImageIcon,
};

export function FileIcon({ filename, className }: { filename: string; className?: string }) {
  const ext = filename.split(".").pop()?.toLowerCase() ?? "";
  const Icon = EXT_ICON[ext] ?? FileGenericIcon;
  return <Icon className={className} />;
}
