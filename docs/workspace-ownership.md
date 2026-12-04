# Desktop workspace ownership

Installed builds bind a new, empty workspace to a verified account UUID. A
different account cannot browse or mutate that workspace through the app. Use a
separate Windows user profile for a second workspace. This does not encrypt
files or stop a person who can access the original Windows profile's files
directly.

Legacy workspaces have no verified owner. They are preserved but locked; the
app does not assign or migrate them to the first user to log in. Before any
upgrade of a real library, document verified custody, make a separate backup,
and review the migration/recovery workflow with the owner. This fail-closed
branch is not yet a seamless upgrade for existing users. Verify on Windows.
