-- AI tooling. Endpoints/models live in one table so a version bump is a
-- one-line change.
local ollama = { name = "ollama", model = "qwen2.5-coder:7b" }

return {
  -- Inline completion (replaces the old `config = function() setup({}) end`)
  -- { "supermaven-inc/supermaven-nvim", event = "InsertEnter", opts = {} },

  -- Chat / inline / cmd against a local Ollama server (default http://localhost:11434,
  -- or $OLLAMA_HOST). Uses the current CodeCompanion schema: `interactions`
  -- (formerly `strategies`) and `adapter = { name, model }`.
  {
    "supermaven-inc/supermaven-nvim",
    "saghen/blink.compat",
    event = "InsertEnter",
    cmd = {
      "SupermavenUseFree",
    },
    opts = function()
      require("supermaven-nvim.completion_preview").suggestion_group = "SupermavenSuggestion"
      LazyVim.cmp.actions.ai_accept = function()
        local suggestion = require("supermaven-nvim.completion_preview")
        if suggestion.has_suggestion() then
          LazyVim.create_undo()
          vim.schedule(function()
            suggestion.on_accept_suggestion()
          end)
          return true
        end
      end
      local ret = {
        keymaps = {
          accept_suggestion = nil, -- handled by nvim-cmp / blink.cmp
        },
        disable_inline_completion = vim.g.ai_cmp,
        ignore_filetypes = { "bigfile", "snacks_input", "snacks_notif" },
      }
      return ret
    end,
  },
}
