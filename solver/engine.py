from typing import Tuple, Dict, List, Set, Optional
from solver.board import SudokuBoard

class SudokuSolver:
    """
    負責本地 25x25 數獨的高效求解引擎。
    支援約束傳播、前綴路徑引導，以及可用於分布式工作切分的限制深度回溯搜尋。
    """
    def __init__(self, board: SudokuBoard):
        self.initial_board = board  # 初始未解的數獨盤面

    def constraint_propagation(self, board: SudokuBoard) -> Tuple[bool, Dict[Tuple[int, int], List[int]]]:
        """
        運用「唯一候選數 (Naked Single)」邏輯進行本地約束傳播。
        當某個格子只有唯一合法的候選數時，直接將其填入並遞迴更新受影響的格子。
        
        回傳值：
            - bool: 是否未發生衝突（True 代表傳播成功；False 代表發現死路/矛盾）
            - dict: 本次傳播中被填入的格子及其值的記錄（可用於調試或回復狀態）
        """
        filled_history = {}
        changed = True
        
        while changed:
            changed = False
            # 獲取所有空格
            empty_cells = []
            for r in range(25):
                for c in range(25):
                    if board.matrix[r][c] == 0:
                        empty_cells.append((r, c))
            
            for r, c in empty_cells:
                choices = board.get_choices(r, c)
                
                # 矛盾點偵測：空格卻沒有任何合法候選數，代表此分支為絕對死路
                if len(choices) == 0:
                    return False, filled_history
                
                # Naked Single 唯一候選數判定
                if len(choices) == 1:
                    val = list(choices)[0]
                    board.matrix[r][c] = val
                    filled_history[(r, c)] = val
                    changed = True
                    break  # 盤面已改變，重新掃描以進行遞迴剪枝
                    
        return True, filled_history

    def apply_prefix_path(self, board: SudokuBoard, path_prefix: str) -> bool:
        """
        在複製的盤面上套用特定決策路徑前綴（例如: "0,5=12|14,3=25"）。
        這能將當前節點帶入 P2P 網絡分配的「平行宇宙」分支中。
        
        回傳：
            - bool: 套用路徑後是否依然合法（未發生衝突）
        """
        if not path_prefix or path_prefix.strip() == "":
            return True
            
        try:
            decisions = path_prefix.split("|")
            for decision in decisions:
                # 解析格式 "row,col=val"
                coord, val_str = decision.split("=")
                r_str, c_str = coord.split(",")
                r, c, val = int(r_str), int(c_str), int(val_str)
                
                # 驗證此一步驟是否依然符合當前盤面規則
                if board.matrix[r][c] != 0:
                    if board.matrix[r][c] == val:
                        continue
                    return False  # 格子已被填入不同數字，路徑衝突
                    
                if not board.is_valid_move(r, c, val):
                    return False  # 違背 25x25 數獨約束
                    
                board.matrix[r][c] = val
            return True
        except Exception:
            return False  # 前綴格式解析錯誤或不合法

    def solve_backtrack_limited(self, path_prefix: str, max_depth: int) -> Tuple[str, List[str], Optional[str]]:
        """
        限制深度的回溯搜尋演算法（Distributed Search 核心）。
        
        運作邏輯：
            1. 複製初始盤面，並套用 path_prefix 所指定的決策分支。
            2. 執行約束傳播優化盤面，縮小搜尋空間。
            3. 如果已解出，回傳 "SOLVED"。
            4. 如果達到 max_depth 限制且仍未解完：
               - 不再向下遞迴，而是「切分（Split）」當前搜尋樹。
               - 找出下一個最適合分支的格子（MRV 啟發式），產生一組新的子任務路徑（Subtasks）。
               - 回傳 "UNSOLVED_SPLIT" 與子任務清單，供 P2P 系統進行 Work Stealing。
            5. 若 max_depth 還足夠，則繼續本地回溯。
            
        回傳值：
            - status (str): "SOLVED" / "DEAD_END" / "UNSOLVED_SPLIT"
            - subtasks (list[str]): 切分出來的子任務前綴列表（僅在 status 為 UNSOLVED_SPLIT 時有值）
            - solution (str): 序列化的成功盤面字串（僅在 status 為 SOLVED 時有值）
        """
        # 1. 建立當前分支的獨立沙盒盤面
        working_board = self.initial_board.clone()
        
        # 2. 套用路徑前綴
        if not self.apply_prefix_path(working_board, path_prefix):
            return "DEAD_END", [], None
            
        # 3. 執行本地邏輯傳播
        valid, _ = self.constraint_propagation(working_board)
        if not valid:
            return "DEAD_END", [], None
            
        # 4. 檢查是否已被約束傳播直接解完
        if working_board.is_solved():
            return "SOLVED", [], working_board.to_string()
            
        # 5. 獲取當前盤面上，候選數最少（MRV）的空格作為下一步決策點
        empty_cells = working_board.get_empty_cells_sorted()
        if not empty_cells:
            # 無空格但未通過 is_solved 代表有衝突發生
            return "DEAD_END", [], None
            
        target_cell = empty_cells[0]
        r, c = target_cell
        choices = working_board.get_choices(r, c)
        
        if not choices:
            return "DEAD_END", [], None

        # 6. 【核心：切分判斷】若達到限制深度，則切分子樹任務並返回，全網共享！
        if max_depth <= 0:
            subtasks = []
            for val in choices:
                # 串接新的決策路徑
                new_decision = f"{r},{c}={val}"
                new_prefix = f"{path_prefix}|{new_decision}" if path_prefix else new_decision
                subtasks.append(new_prefix)
            return "UNSOLVED_SPLIT", subtasks, None

        # 7. 若仍有深度，則本地繼續進行深度優先回溯搜尋
        for val in choices:
            new_decision = f"{r},{c}={val}"
            new_prefix = f"{path_prefix}|{new_decision}" if path_prefix else new_decision
            
            # 遞迴呼叫，深度遞減 1
            status, sub_list, sol = self.solve_backtrack_limited(new_prefix, max_depth - 1)
            
            if status == "SOLVED":
                return "SOLVED", [], sol
            elif status == "UNSOLVED_SPLIT":
                # 如果子樹在深處被切分了，將切分出來的任務一路向上传播，回傳給調度器
                return "UNSOLVED_SPLIT", sub_list, None
                
        # 該節點所有候選數皆嘗試過且無解，證實為死路
        return "DEAD_END", [], None