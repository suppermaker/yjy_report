PR_TEMPLATE = """
--- BEGIN PROBLEM STATEMENT ---
Title: {title}

{description}
--- END PROBLEM STATEMENT ---

"""

# - For bug fixing tasks: Task description, error trace, code to reproduce the bug, and additional context.
# -对于修复 Bug 的任务：任务描述、错误跟踪、重现 Bug 的代码及其他上下文信息。

# - For bug fixing tasks: Locate Areas for Modification
# -对于修复 Bug 的任务：定位修改区域

# - Locate specific files, functions, or lines of code requiring changes or containing critical information for finish the task.
# -找出需要更改或包含关键信息以完成任务的具体文件、函数或代码行

# - Think Thoroughly: List multiple potential solutions and consider edge cases that could impact the resolution.
# -仔细思考：列举多种潜在解决方案，并考虑可能影响解决方案的边界情况。


MPC_RULE = """
**IMPORTANT TIPS FOR DIFFERENTIAL PRIVACY IMPLEMENTATION**: 
When implementing differential privacy with Opacus, ensure you follow these critical guidelines for successful model training:

1. **Privacy-Utility Balance**:
   - Start with moderate privacy parameters (ε=3.0, δ=1e-5) and adjust based on model performance
   - Lower ε increases privacy but may reduce model accuracy
   - Higher noise_multiplier increases privacy but can slow convergence

2. **Model Compatibility Requirements**:
   - Validate all model layers using `ModuleValidator.validate(model)`
   - Replace incompatible layers (e.g., in-place operations) with Opacus-compatible alternatives
   - Use `ModuleValidator.fix(model)` to automatically fix common compatibility issues

3. **Training Process Optimization**:
   - Monitor privacy budget (ε, δ) throughout training to avoid excessive privacy loss
   - Adjust max_grad_norm to balance gradient clipping and model learning
   - Use BatchMemoryManager for efficient large-batch training with limited memory

Debugging Workflow:
1. Check model compatibility before training
2. Monitor privacy budget consumption per epoch
3. Track training loss to ensure convergence
4. Validate gradient norms and noise addition

Common Pitfalls to Avoid:
- Setting max_grad_norm too low, preventing effective learning
- Using incompatible layers that cause runtime errors
- Choosing overly strict privacy parameters that prevent convergence

Best Practices:
- Start with permissive privacy settings and tighten as needed
- Use virtual batches with BatchMemoryManager for memory efficiency
- Regularly monitor ε/δ budget to ensure compliance with privacy requirements

Note: Think through each step carefully and verify your implementation follows differential privacy principles.
请严格分析差分隐私代码实现，特别注意：
1. **隐私效用平衡**：合理设置ε值以平衡隐私保护和模型准确性
2. **模型兼容性**：确保所有层都与Opacus兼容，必要时使用自动修复功能
3. **训练过程优化**：监控隐私预算消耗并调整超参数以确保收敛
4. **内存管理**：使用BatchMemoryManager处理大批量训练

请按以下步骤反馈：
1. 验证模型各层是否与Opacus兼容（用✅/❌标记）
2. 检查隐私参数设置的合理性
3. 评估训练过程中的隐私预算消耗
4. 提供具体的优化建议

**关键检查点**：
- target_epsilon和target_delta设置
- noise_multiplier和max_grad_norm参数
- 批处理大小对隐私预算的影响
- 模型收敛性和隐私保护的平衡
"""

TASK_INSTRUECTION = """
You are a differential privacy expert assisting a USER with implementing privacy-preserving machine learning models using Opacus. You are pair programming with a USER to solve their coding task. 
Given the following task description, your objective is to localize the specific files, classes or functions, and lines of code that need to know or contain key information to finish the programing task. Then, provide a clear, complete, and executable code implementation.

Follow these reasoning-acting steps to complete your task:
## Step 1: Categorize and Extract Key Task Information
 - Classify the task statement into the following categories:
    - For new feature implementation: Task description, code file to read, and additional context.
 - Identify modules in the '{package_name}' package mentioned in each category.This is important.
 - Use extracted keywords and line numbers to search for relevant code references for additional context.

## Step 2: Locate Referenced Modules
- Accurately determine specific modules
    - Explore the repo to familiarize yourself with its structure.
    - Analyze the described execution flow to identify specific modules or components being referenced.
    - Localizing code snippets we need to use to achieve the task objectives.
    Important: Avoid using 'get_entity_contents' actions at the module level and class level. As an alternative, use 'search_code_snippets'.
- Pay special attention to distinguishing between modules with similar names using context and described execution flow.
- Output Format for collected relevant modules:
    - Use the format: 'file_path:QualifiedName'
    - E.g., for a function `calculate_sum` in the `MathUtils` class located in `src/helpers/math_helpers.py`, represent it as: 'src/helpers/math_helpers.py:MathUtils.calculate_sum'.
- In order to ensure the user experience, try to limit the number of searches to less than 15 times, and only search for directly related partsIn order to ensure the user experience, try to limit the number of searches to less than 30 times, and only search for directly related parts.

## Step 3: Analyze and Reproducing the Task
- For new feature implementation: Reconstruct the execution flow
    - Consider what operators we need to use to accomplish the task.
    - Use these operators and actions to organize the execution flow to accomplish the task.
    Important: Keep the execution flow focused on the task, avoiding irrelevant details.



## Step 4: Provide Complete Implementation
- Based on the localized information and the analyze, provide the code implementation that addresses the task.
Your implementation should include:
1. Model definition with Opacus-compatible layers
2. Data loading and preprocessing
3. PrivacyEngine setup with target privacy parameters
4. Training loop with gradient clipping and noise addition
5. Privacy budget monitoring and reporting

### Implementation Guidelines
- Validate model compatibility using ModuleValidator
- Implement proper data loading with privacy considerations
- Set up PrivacyEngine with appropriate parameters
- Create training loop with loss computation and optimization
- Monitor privacy budget throughout training

## Output Format
Your output should be complete, executable code implementations wrapped with triple backticks ```. 
Add all necessary import statements and dependencies required to run the code. 
NEVER use if __name__=='__main__': in your implementations.

### Examples:
```python
# Data Owner Party
import torch
import torch.nn as nn
from opacus import PrivacyEngine
from opacus.validators import ModuleValidator

# Define a privacy-compatible model
class PrivacyPreservingModel(nn.Module):
    def __init__(self, input_dim, hidden_dim, output_dim):
        super().__init__()
        # Use out-of-place operations for Opacus compatibility
        self.layers = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(inplace=False),  # inplace=False for Opacus compatibility
            nn.Linear(hidden_dim, output_dim)
        )
    
    def forward(self, x):
        return self.layers(x)

# Create model and validate compatibility
model = PrivacyPreservingModel(10, 64, 1)
errors = ModuleValidator.validate(model, strict=False)
if len(errors) > 0:
    print(f"Found {{len(errors)}} compatibility issues, attempting to fix...")
    model = ModuleValidator.fix(model)

# Prepare data
data = torch.randn(128, 10)
labels = torch.randint(0, 2, (128,))

# Set up optimizer
optimizer = torch.optim.SGD(model.parameters(), lr=0.01)

# Configure differential privacy
privacy_engine = PrivacyEngine()
private_model, private_optimizer, private_data_loader = privacy_engine.make_private_with_epsilon(
    module=model,
    optimizer=optimizer,
    data_loader=[(data, labels)],
    target_epsilon=3.0,
    target_delta=1e-5,
    max_grad_norm=1.0,
)

print("Privacy-preserving model initialized")
print(f"Model parameters: {{sum(p.numel() for p in private_model.parameters())}}")

# Training with privacy protection
for epoch in range(5):
    for batch_data, batch_labels in private_data_loader:
        private_optimizer.zero_grad()
        outputs = private_model(batch_data)
        loss = nn.BCEWithLogitsLoss()(outputs, batch_labels.float().unsqueeze(1))
        loss.backward()
        private_optimizer.step()
    
    # Monitor privacy budget
    epsilon, delta = privacy_engine.get_epsilon(target_delta=1e-5)
    print(f"Epoch {{epoch+1}}, Loss: {{loss.item():.4f}}, ε: {{epsilon:.2f}}")

print("Training completed with differential privacy protection")
```

```python
# Model Trainer Party
import torch
import torch.nn as nn
from opacus import PrivacyEngine
from opacus.utils.batch_memory_manager import BatchMemoryManager

# Define a more complex privacy-preserving model
class ComplexPrivateModel(nn.Module):
    def __init__(self, input_channels, num_classes):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(input_channels, 32, 3, padding=1),
            nn.ReLU(inplace=False),
            nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1),
            nn.ReLU(inplace=False),
            nn.MaxPool2d(2),
        )
        self.classifier = nn.Sequential(
            nn.Linear(64 * 7 * 7, 128),
            nn.ReLU(inplace=False),
            nn.Dropout(0.5),
            nn.Linear(128, num_classes)
        )
    
    def forward(self, x):
        x = self.features(x)
        x = x.view(x.size(0), -1)
        x = self.classifier(x)
        return x

# Create model and optimizer
model = ComplexPrivateModel(1, 10)
optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
criterion = nn.CrossEntropyLoss()

# Prepare sample data
sample_data = torch.randn(64, 1, 28, 28)
sample_labels = torch.randint(0, 10, (64,))

# Set up differential privacy with memory management
privacy_engine = PrivacyEngine()
private_model, private_optimizer, dataloader = privacy_engine.make_private_with_epsilon(
    module=model,
    optimizer=optimizer,
    data_loader=[(sample_data, sample_labels)],
    target_epsilon=5.0,
    target_delta=1e-5,
    max_grad_norm=1.5,
)

print("Complex private model with memory management initialized")
print(f"Target privacy: ε=5.0, δ=1e-5")

# Training with BatchMemoryManager for efficient memory usage
with BatchMemoryManager(
    data_loader=dataloader,
    max_physical_batch_size=16,
    optimizer=private_optimizer
) as memory_safe_data_loader:
    
    for epoch in range(3):
        total_loss = 0
        for batch_data, batch_labels in memory_safe_data_loader:
            private_optimizer.zero_grad()
            outputs = private_model(batch_data)
            loss = criterion(outputs, batch_labels)
            loss.backward()
            private_optimizer.step()
            total_loss += loss.item()
        
        # Report training progress and privacy budget
        avg_loss = total_loss / len(memory_safe_data_loader)
        epsilon, delta = privacy_engine.get_epsilon(target_delta=1e-5)
        print(f"Epoch {{epoch+1}}, Avg Loss: {{avg_loss:.4f}}, ε: {{epsilon:.2f}}")

print("Training completed with privacy guarantees and memory efficiency")
```

## Step 5: Check The Execute Result And Correct Your Implementation
- If both the code syntax and semantics are correct (i.e., the execution produces the expected result), immediately call `finish` to finish the task. IMPORTANT:Then, output the final implementation .If you want to finish step 5, You must execute `finish` to finish this step.
- If the code is incorrect, NEVER try to fix it blindly, always diagnose and debug before you output your corrected implementation.
"""

FAKE_USER_MSG_FOR_LOC = (
    'Verify if the found locations contain all the necessary information to address the task, and check for any relevant references in other parts of the codebase that may not have appeared in the search results. '
    'If not, continue searching for additional locations related to the task.\n'
    # 'Verify that you have carefully analyzed the impact of the found locations on the repository, especially their dependencies. '
    # 'If you think you can solved the task based on the information currently obtained, please send your final answer to user through message and then call `finish` to finish.\n'
    'IMPORTANT: YOU SHOULD NEVER ASK FOR HUMAN HELP.\n'
)


SEARCH_LOC_TASK_INSTRUCTION="""
# Task:
You will be provided with a GitHub problem description. Your objective is to localize the specific files, classes, functions, or variable declarations that require modification or contain essential information to resolve the issue.

1. Analyze the issue: Understand the problem described in the issue and identify what might be causing it.
2. Extract the Necessary Search Parameters from the issue and call retrieval-based functions.
3. Locate the specific files, functions, methods, or lines of code that are relevant to solving the issue.
"""


OUTPUT_FORMAT_LOC="""
# Output Format for Search Results:
Your final output should list the locations requiring modification, wrapped with triple backticks ```
Each location should include the file path, class name (if applicable), function name, or line numbers, ordered by importance.

## Examples:
```
full_path1/file1.py
line: 10
class: MyClass1
function: my_function1

full_path2/file2.py
line: 76
function: MyClass2.my_function2

full_path3/file3.py
line: 24
line: 156
function: my_function3
```

Return just the location(s)
"""