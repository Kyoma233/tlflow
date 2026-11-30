# 贡献

欢迎提 issue 和 PR。几个原则：

1. **不要引入需要 PS 之外的渲染依赖**（比如自己写 RAW 解码）——颜色必须由 ACR 决定
2. 新增参数请同时更新 `README.md` 的参数表
3. `tests/` 里的测试不能依赖 Photoshop / ffmpeg（CI 跑不了）
4. 提交前跑一遍：`python -m compileall -q src && pytest -q`

## 想加的功能（欢迎认领）

- [ ] 内置调色预设库（Velvia 日落 / 夜景保护 / 清淡自然）
- [ ] 竖屏（9:16）与方形输出
- [ ] 关键帧式曝光过渡（不止起止两点）
- [ ] 支持 Canon/Nikon 等其他相机的 sidecar 字段
- [ ] 配乐库（CC0）