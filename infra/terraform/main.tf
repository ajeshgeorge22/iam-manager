# Configures an existing Keycloak for the platform outside a developer machine: HTTPS only, no direct grants,
# exact redirect address, narrow token scope. People and their roles come from your directory, not from here.
terraform {
  required_version = ">= 1.9"
  required_providers {
    keycloak = { source = "keycloak/keycloak", version = "~> 5.4" }
  }
}

variable "keycloak_url" {
  type = string
  validation {
    condition     = startswith(var.keycloak_url, "https://")
    error_message = "Keycloak must be reached over HTTPS."
  }
}

variable "public_url" {
  description = "Address of the web application, for example https://iam-architect.example.com"
  type        = string
  validation {
    condition     = startswith(var.public_url, "https://") && !endswith(var.public_url, "/")
    error_message = "Use an https address without a slash at the end."
  }
}

variable "organization" {
  description = "Organisation slug that people of this realm belong to."
  type        = string
  default     = "northstar"
}

# Credentials come from KEYCLOAK_CLIENT_ID and KEYCLOAK_CLIENT_SECRET in the environment.
provider "keycloak" {
  url   = var.keycloak_url
  realm = "master"
}

locals {
  roles = toset(["architect", "security_reviewer", "release_manager", "platform_admin", "auditor"])
}

resource "keycloak_realm" "platform" {
  realm                       = var.organization
  enabled                     = true
  ssl_required                = "all"
  registration_allowed        = false
  reset_password_allowed      = false
  access_token_lifespan       = "5m"
  sso_session_idle_timeout    = "30m"
  sso_session_max_lifespan    = "10h"
  default_signature_algorithm = "RS256"

  security_defenses {
    brute_force_detection {
      max_login_failures = 5
    }
  }
}

resource "keycloak_role" "platform" {
  for_each = local.roles
  realm_id = keycloak_realm.platform.id
  name     = each.key
}

resource "keycloak_openid_client" "web" {
  realm_id                        = keycloak_realm.platform.id
  client_id                       = "iam-architect-web"
  access_type                     = "CONFIDENTIAL"
  standard_flow_enabled           = true
  implicit_flow_enabled           = false
  direct_access_grants_enabled    = false
  service_accounts_enabled        = false
  full_scope_allowed              = false
  pkce_code_challenge_method      = "S256"
  valid_redirect_uris             = ["${var.public_url}/api/auth/callback"]
  valid_post_logout_redirect_uris = ["${var.public_url}/login"]
  web_origins                     = []
}

resource "keycloak_generic_role_mapper" "web" {
  for_each  = local.roles
  realm_id  = keycloak_realm.platform.id
  client_id = keycloak_openid_client.web.id
  role_id   = keycloak_role.platform[each.key].id
}

resource "keycloak_openid_audience_protocol_mapper" "api" {
  realm_id                 = keycloak_realm.platform.id
  client_id                = keycloak_openid_client.web.id
  name                     = "platform-api-audience"
  included_custom_audience = "iam-architect-api"
  add_to_id_token          = false
}

resource "keycloak_openid_hardcoded_claim_protocol_mapper" "organization" {
  realm_id    = keycloak_realm.platform.id
  client_id   = keycloak_openid_client.web.id
  name        = "organization"
  claim_name  = "org"
  claim_value = var.organization
}

# Used by the job that suspends agents whose owner no longer has an account. It can read people and nothing else.
resource "keycloak_openid_client" "directory" {
  realm_id                     = keycloak_realm.platform.id
  client_id                    = "iam-architect-directory"
  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = true
  full_scope_allowed           = false
}

resource "keycloak_openid_client_optional_scopes" "directory" {
  realm_id        = keycloak_realm.platform.id
  client_id       = keycloak_openid_client.directory.id
  optional_scopes = ["kc-admin-api"]
}

data "keycloak_openid_client" "realm_management" {
  realm_id  = keycloak_realm.platform.id
  client_id = "realm-management"
}

data "keycloak_role" "reads_people" {
  for_each  = toset(["view-users", "query-users"])
  realm_id  = keycloak_realm.platform.id
  client_id = data.keycloak_openid_client.realm_management.id
  name      = each.key
}

resource "keycloak_openid_client_service_account_role" "directory" {
  for_each                = data.keycloak_role.reads_people
  realm_id                = keycloak_realm.platform.id
  service_account_user_id = keycloak_openid_client.directory.service_account_user_id
  client_id               = data.keycloak_openid_client.realm_management.id
  role                    = each.value.name
}

resource "keycloak_generic_role_mapper" "directory" {
  for_each  = data.keycloak_role.reads_people
  realm_id  = keycloak_realm.platform.id
  client_id = keycloak_openid_client.directory.id
  role_id   = each.value.id
}

output "directory_client_secret" {
  description = "Store this in the iam-architect-maintenance Secret as DIRECTORY_CLIENT_SECRET."
  value       = keycloak_openid_client.directory.client_secret
  sensitive   = true
}

output "web_client_secret" {
  description = "Store this in the iam-architect-web Secret as WEB_CLIENT_SECRET. It is also in the Terraform state, so protect the state."
  value       = keycloak_openid_client.web.client_secret
  sensitive   = true
}
