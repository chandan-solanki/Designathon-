import { Skeleton } from "@/components/ui/skeleton";

export default function ChatLoading() {
  return (
    <div className="flex h-full min-w-0 flex-col">
      <div className="flex min-h-[52px] items-center border-b border-border px-4.5 py-2.5 sm:px-6">
        <Skeleton className="h-5 w-40" />
      </div>
      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 p-4 py-8 sm:p-6">
        {Array.from({ length: 3 }).map((_, i) => (
          <div key={i} className="flex gap-3.5">
            <Skeleton className="size-[26px] shrink-0 rounded-full" />
            <div className="flex-1 flex-col gap-2">
              <Skeleton className="h-4 w-3/4" />
              <Skeleton className="mt-2 h-4 w-1/2" />
            </div>
          </div>
        ))}
      </div>
      <div className="mx-auto w-full max-w-3xl p-4 sm:p-6">
        <Skeleton className="h-12 w-full rounded-lg" />
      </div>
    </div>
  );
}
