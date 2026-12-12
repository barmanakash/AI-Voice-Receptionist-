import { redirect } from "next/navigation";

export default function Home() {
  // The middleware sends signed-out visitors from /dashboard on to /login.
  redirect("/dashboard");
}
