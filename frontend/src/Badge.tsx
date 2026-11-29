export default function Badge({ status }: { status: string }) {
  return <span className={`badge b-${status}`}>{status}</span>
}
