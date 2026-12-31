import type { Metadata } from "next";
import AuthForm from "@/components/account/AuthForm";

export const metadata: Metadata = { title: "Create an account", robots: { index: false, follow: false } };

export default function Register() {
  return (
    <>
      <h1>Create an account</h1>
      <p className="sub">An account lets you sign in on any device. Google sign-in is planned for later.</p>
      <AuthForm mode="register" />
    </>
  );
}
