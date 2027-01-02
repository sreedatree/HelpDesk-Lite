import AdminWorkspace from "../../../admin-workspace";

export default async function Page({ params }: { params: Promise<{ section: string }> }) {
  return <AdminWorkspace section={(await params).section} />;
}
