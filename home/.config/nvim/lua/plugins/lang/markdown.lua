-- Markdown. The `lang.markdown` extra provides render-markdown, markdown-preview,
-- prettier/markdownlint-cli2 installs and treesitter parsers. Formatter and linter
-- policy lives in core/formatting.lua and core/linting.lua.
return {
  {
    "MeanderingProgrammer/render-markdown.nvim",
    -- Carried over from your config. If `:checkhealth render-markdown` reports
    -- this key as unknown for your plugin version, delete it.
    opts = {
      line_breaks = true,
      heading = {
        enabled = true,
        render_modes = false,
        atx = true,
        setext = true,
        sign = true,
        icons = { "󰲡 ", "󰲣 ", "󰲥 ", "󰲧 ", "󰲩 ", "󰲫 " },
        position = "overlay",
        signs = { "󰫎 " },
        width = "full",
        left_margin = 0,
        left_pad = 0,
        right_pad = 0,
        min_width = 0,
        border = false,
        border_virtual = false,
        border_prefix = false,
        above = "▄",
        below = "▀",
        show_underline = false,
        backgrounds = {
          "RenderMarkdownH1Bg",
          "RenderMarkdownH2Bg",
          "RenderMarkdownH3Bg",
          "RenderMarkdownH4Bg",
          "RenderMarkdownH5Bg",
          "RenderMarkdownH6Bg",
        },
        foregrounds = {
          "RenderMarkdownH1",
          "RenderMarkdownH2",
          "RenderMarkdownH3",
          "RenderMarkdownH4",
          "RenderMarkdownH5",
          "RenderMarkdownH6",
        },
        custom = {},
      },
    },
  },
}
