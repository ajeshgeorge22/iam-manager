terraform {
  required_version = ">= 1.9"
  required_providers {
    keycloak = {
      source  = "keycloak/keycloak"
      version = "~> 5.0"
    }
  }
}

# Connection settings come from KEYCLOAK_* environment variables, never from this file.
provider "keycloak" {}

variable "realm_id" {
  type        = string
  description = "Existing realm that receives the client."
}

variable "redirect_uris" {
  type        = list(string)
  description = "Exact redirect addresses. Wildcards are rejected."
  validation {
    condition     = alltrue([for u in var.redirect_uris : !strcontains(u, "*")])
    error_message = "Redirect addresses must not contain wildcards."
  }
}

resource "keycloak_openid_client" "store_app" {
  realm_id                     = var.realm_id
  client_id                    = "store-app"
  name                         = "Store application"
  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = false
  pkce_code_challenge_method   = "S256"
  valid_redirect_uris          = var.redirect_uris
  access_token_lifespan        = "300"
}

resource "keycloak_openid_audience_protocol_mapper" "inventory" {
  realm_id                 = var.realm_id
  client_id                = keycloak_openid_client.store_app.id
  name                     = "inventory-api-audience"
  included_custom_audience = "inventory-api"
  add_to_access_token      = true
  add_to_id_token          = false
}
