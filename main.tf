provider "google" {
  project = "skillcraft-ai-61060"
}

resource "google_identity_platform_config" "default" {
  project = "skillcraft-ai-61060"
  sign_in {
    phone_number {
      enabled = true
    }
    email {
      enabled = true
    }
  }
}
