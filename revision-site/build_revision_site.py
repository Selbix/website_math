from __future__ import annotations

import html
import json
import re
import textwrap
from pathlib import Path

import fitz
from exam_quiz_content import EXAM_RECAP, build_quiz_bank


ROOT = Path(__file__).resolve().parent
PDF_ROOT = ROOT.parent


def compact(html: str) -> str:
    return textwrap.dedent(html).strip() + "\n"


SUP_SUB_RE = re.compile(r"<(sub|sup)>(.*?)</\1>", re.S)
FORMULA_RE = re.compile(r'<div class="formula"><code>(.*?)</code></div>', re.S)
SQRT_RE = re.compile(r"sqrt\(([^()]+)\)")
PREFIX_TEXT_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 /-]*:)\s*(.*)$", re.S)
GENERIC_INLINE_TOKEN_RE = re.compile(r"\b(?:[A-Za-z]+(?:_\{[^}]+\}|_[A-Za-z0-9]+|\^\{[^}]+\}|\^[A-Za-z0-9+\-/]+)+)\b")


SYMBOL_REPLACEMENTS = {
    "θ": r"\theta",
    "η": r"\eta",
    "μ": r"\mu",
    "κ": r"\kappa",
    "γ": r"\gamma",
    "β": r"\beta",
    "α": r"\alpha",
    "σ": r"\sigma",
    "δ": r"\delta",
    "ε": r"\epsilon",
    "λ": r"\lambda",
    "ℓ": r"\ell",
    "∇": r"\nabla",
    "∂": r"\partial",
    "∑": r"\sum",
    "∏": r"\prod",
    "⊙": r"\odot",
    "≤": r"\le",
    "≥": r"\ge",
    "≠": r"\ne",
    "≈": r"\approx",
    "∞": r"\infty",
    "←": r"\leftarrow",
    "→": r"\to",
}

ASCII_MATH_WORD_REPLACEMENTS = {
    "theta": r"\theta",
    "eta": r"\eta",
    "mu": r"\mu",
    "kappa": r"\kappa",
    "gamma": r"\gamma",
    "beta": r"\beta",
    "sigma": r"\sigma",
    "delta": r"\delta",
    "rho": r"\rho",
    "nabla": r"\nabla",
    "odot": r"\odot",
}

INLINE_MATH_REPLACEMENTS = [
    ("w_{t+1} = w_t - (nabla^2 f(w_t))^{-1} nabla f(w_t)", r"w_{t+1} = w_t - (\nabla^2 f(w_t))^{-1} \nabla f(w_t)"),
    ("theta_{t+1} = theta_t - (nabla^2 f(theta_t))^{-1} nabla f(theta_t)", r"\theta_{t+1} = \theta_t - (\nabla^2 f(\theta_t))^{-1} \nabla f(\theta_t)"),
    ("f(theta) >= f(theta0) + <nabla f(theta0), theta-theta0> + (mu/2)||theta-theta0||^2", r"f(\theta) \ge f(\theta_0) + \langle \nabla f(\theta_0), \theta - \theta_0 \rangle + (\mu/2)\|\theta - \theta_0\|^2"),
    ("delta^{(k)} = (W^{(k+1)})^T delta^{(k+1)} odot sigma'(z^{(k)})", r"\delta^{(k)} = (W^{(k+1)})^T \delta^{(k+1)} \odot \sigma'(z^{(k)})"),
    ("P(Y=i|X=x) = exp(z_i) / sum_k exp(z_k)", r"P(Y=i \mid X=x) = \exp(z_i) / \sum_k \exp(z_k)"),
    ("theta_{t+1} = theta_t - eta_t nabla f(theta_t) + beta_t (theta_t - theta_{t-1})", r"\theta_{t+1} = \theta_t - \eta_t \nabla f(\theta_t) + \beta_t(\theta_t - \theta_{t-1})"),
    ("theta_{t+1} = theta_t - eta nabla f(theta_t)", r"\theta_{t+1} = \theta_t - \eta \nabla f(\theta_t)"),
    ("h_{t+1} = tanh(W_HH h_t + W_IH x_{t+1} + b)", r"h_{t+1} = \tanh(W_{HH} h_t + W_{IH} x_{t+1} + b)"),
    ("w_{t+1} = w_t + y_i x_i", r"w_{t+1} = w_t + y_i x_i"),
    ("y_i <w_t, x_i> <= 0", r"y_i \langle w_t, x_i \rangle \le 0"),
    ("f(theta) = (1/n) sum_i f_i(theta)", r"f(\theta) = (1/n)\sum_i f_i(\theta)"),
    ("rho^200 = 10^-3", r"\rho^{200} = 10^{-3}"),
    ("rho^600 = 10^-9", r"\rho^{600} = 10^{-9}"),
    ("rho^k = 10^-9", r"\rho^k = 10^{-9}"),
    ("rho = 1 - min(mu, 1/n)", r"\rho = 1 - \min(\mu, 1/n)"),
    ("gamma_t = 1/sqrt(t)", r"\gamma_t = 1/\sqrt{t}"),
    ("1/sqrt(k)", r"1/\sqrt{k}"),
    ("1/sqrt(t)", r"1/\sqrt{t}"),
    ("1/t^2", r"1/t^2"),
    ("1/k", r"1/k"),
    ("1/t", r"1/t"),
    ("n^-1/4", r"n^{-1/4}"),
    ("n^1/4", r"n^{1/4}"),
    ("n^1/2", r"n^{1/2}"),
    ("n^-3", r"n^{-3}"),
    ("n^5/4", r"n^{5/4}"),
    ("n^6", r"n^6"),
    ("n^4", r"n^4"),
    ("n^3", r"n^3"),
    ("10^-9", r"10^{-9}"),
    ("10^-3", r"10^{-3}"),
]


def convert_sup_sub(text: str) -> str:
    while True:
        updated = SUP_SUB_RE.sub(
            lambda match: (
                "_{" + convert_sup_sub(match.group(2)) + "}"
                if match.group(1) == "sub"
                else "^{" + convert_sup_sub(match.group(2)) + "}"
            ),
            text,
        )
        if updated == text:
            return updated
        text = updated


def to_latex_expression(raw_expr: str) -> str:
    expr = convert_sup_sub(raw_expr)
    expr = re.sub(r"</?code>", "", expr)
    expr = re.sub(r"<[^>]+>", "", expr)
    expr = html.unescape(expr).replace("\xa0", " ")
    expr = re.sub(r"\s+", " ", expr).strip()
    expr = expr.replace("||", r"\|")
    expr = re.sub(r"<([^<>]*,[^<>]*)>", r"\\langle \1 \\rangle", expr)
    expr = expr.replace(" | ", r" \mid ")
    expr = expr.replace("->", r"\to")
    expr = expr.replace("!=", r"\neq ")
    expr = re.sub(r"\bexp\(", r"\\exp(", expr)
    expr = re.sub(r"(?<!\\)\blog(?=\(|\s)", r"\\log", expr)
    expr = re.sub(r"\btanh\(", r"\\tanh(", expr)
    expr = re.sub(r"\bdiag\(", r"\\operatorname{diag}(", expr)
    expr = re.sub(r"(?<!\\)\bmax(?=\(|_)", r"\\max", expr)
    expr = re.sub(r"(?<!\\)\bmin(?=\(|_)", r"\\min", expr)
    expr = re.sub(r"(?<!\\)\bargmin(?=\b|_)", r"\\operatorname{argmin}", expr)
    expr = re.sub(r"(?<!\\)\bargmax(?=\b|_)", r"\\operatorname{argmax}", expr)
    expr = re.sub(r"\bVar(?=\()", r"\\operatorname{Var}", expr)
    expr = re.sub(r"\bE(?=\[)", r"\\mathbb{E}", expr)
    while SQRT_RE.search(expr):
        expr = SQRT_RE.sub(r"\\sqrt{\1}", expr)
    for symbol, latex_symbol in SYMBOL_REPLACEMENTS.items():
        expr = expr.replace(symbol, latex_symbol)
    expr = re.sub(r"\\(nabla|partial)(?=[A-Za-z])", r"\\\1 ", expr)
    prefix_match = PREFIX_TEXT_RE.match(expr)
    if prefix_match:
        prefix = prefix_match.group(1).replace("\\", r"\\")
        suffix = prefix_match.group(2)
        suffix = re.sub(r"(?<=[A-Za-z0-9\)\}]) in (?=[A-Za-z\\])", r" \\in ", suffix)
        suffix = re.sub(r"([A-Za-z0-9\)\}])\*", r"\1^*", suffix)
        expr = r"\text{" + prefix + "} " + suffix
    else:
        expr = re.sub(r"(?<=[A-Za-z0-9\)\}]) in (?=[A-Za-z\\])", r" \\in ", expr)
        expr = re.sub(r"([A-Za-z0-9\)\}])\*", r"\1^*", expr)
    if not any(token in expr for token in ("\\", "=", "_{", "^{", r"\sum", r"\prod", r"\theta", r"\delta")):
        expr = r"\text{" + expr.replace("\\", r"\\") + "}"
    return expr


def ascii_math_to_latex(expr: str) -> str:
    expr = expr.strip()
    expr = expr.replace("||", r"\|")
    expr = re.sub(r"<([^<>]*,[^<>]*)>", r"\\langle \1 \\rangle", expr)
    expr = expr.replace(" | ", r" \mid ")
    expr = expr.replace("<=", r"\le")
    expr = expr.replace(">=", r"\ge")
    expr = expr.replace("!=", r"\ne")
    expr = re.sub(r"\bsqrt\(", r"\\sqrt(", expr)
    expr = re.sub(r"\btanh\(", r"\\tanh(", expr)
    expr = re.sub(r"\bexp\(", r"\\exp(", expr)
    expr = re.sub(r"\bsum_(?=[A-Za-z({])", r"\\sum_", expr)
    expr = re.sub(r"\bmin\(", r"\\min(", expr)
    while SQRT_RE.search(expr):
        expr = SQRT_RE.sub(r"\\sqrt{\1}", expr)
    for word, latex_word in ASCII_MATH_WORD_REPLACEMENTS.items():
        pattern = r"(?<![A-Za-z\\])" + re.escape(word) + r"(?=(?:[_^(\{\s\-]|$))"
        expr = re.sub(pattern, lambda _match, replacement=latex_word: replacement, expr)
    expr = re.sub(r"\\(nabla|theta|eta|mu|kappa|gamma|beta|sigma|delta|rho)(?=[A-Za-z])", r"\\\1 ", expr)
    return expr


def render_rich_text(text: str) -> str:
    working = str(text)
    placeholders: dict[str, str] = {}
    token_index = 0

    for raw, latex in sorted(INLINE_MATH_REPLACEMENTS, key=lambda item: len(item[0]), reverse=True):
        if raw not in working:
            continue
        token = f"@@MATH{token_index}@@"
        token_index += 1
        working = working.replace(raw, token)
        placeholders[token] = latex

    def replace_generic_token(match: re.Match[str]) -> str:
        nonlocal token_index
        token = f"@@MATH{token_index}@@"
        token_index += 1
        placeholders[token] = ascii_math_to_latex(match.group(0))
        return token

    working = GENERIC_INLINE_TOKEN_RE.sub(replace_generic_token, working)
    escaped = html.escape(working)
    for token, latex in placeholders.items():
        escaped = escaped.replace(token, f"\\({latex}\\)")
    return escaped


def convert_formula_blocks(page_html: str) -> str:
    return FORMULA_RE.sub(
        lambda match: f'<div class="formula">\\[{to_latex_expression(match.group(1))}\\]</div>',
        page_html,
    )


CHAPTERS = [
    {
        "slug": "01-optimization-foundations-and-basic-descent",
        "label": "Optimization Foundations",
        "title": "Optimization Foundations and Basic Descent Methods",
        "overview": compact(
            """
            <p>This chapter establishes the optimization language used throughout the course: objective functions, gradients, Hessians, level sets, convexity assumptions, conditioning, and the first two baseline descent procedures. It is the point where the machine-learning training problem is explicitly rewritten as an optimization problem.</p>
            <p>It matters because every later optimizer is described as a modification of these baseline ideas. It also connects directly to deep learning: backpropagation computes gradients, while the optimization chapters explain what is done with these gradients and why some problems are easier than others.</p>
            <p>The main storyline is simple: local information about a function is all we can afford in high dimension, so we need assumptions that make this local information globally useful. Convexity, smoothness, and strong convexity are the course's main regularity assumptions for that purpose.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Optimization problem.</strong> Find a minimizer or maximizer of a function over a feasible set. In the lecture language, optimization is "finding the minimal (maximal) value of a function over a set".</li>
              <li><strong>Empirical risk minimization (ERM).</strong> In supervised learning, the objective often has the finite-sum form <code>f(&theta;) = (1/n) &sum;<sub>i=1</sub><sup>n</sup> f<sub>i</sub>(&theta;)</code>, where each <code>f<sub>i</sub></code> is the loss contribution of one observation.</li>
              <li><strong>Gradient.</strong> For a differentiable function <code>f : R<sup>d</sup> -&gt; R</code>, the gradient <code>&nabla;f(&theta;)</code> is the vector of partial derivatives and gives the steepest increase direction.</li>
              <li><strong>Hessian.</strong> <code>&nabla;<sup>2</sup>f(&theta;)</code> is the matrix of second-order partial derivatives and captures local curvature.</li>
              <li><strong>Level set.</strong> <code>C<sub>c</sub> = {&theta; : f(&theta;) = c}</code>. Level sets are the main geometric way to read a function in dimension at least two.</li>
              <li><strong>Critical point.</strong> A point where the gradient is zero. It is a necessary condition for a local extremum, but not every critical point is a minimum.</li>
              <li><strong>Convexity.</strong> A function is convex if its graph lies below the line segment joining any two points, equivalently if it stays above all of its tangents, equivalently if its Hessian is positive semidefinite when twice differentiable.</li>
              <li><strong><code>L</code>-smoothness.</strong> <code>f</code> is <code>L</code>-smooth when its gradient is <code>L</code>-Lipschitz. This gives a global quadratic upper bound around each point.</li>
              <li><strong><code>&mu;</code>-strong convexity.</strong> <code>f</code> is strongly convex when it dominates its tangent plus a quadratic term. This forces a unique minimizer and enables linear convergence rates for gradient descent.</li>
              <li><strong>Condition number.</strong> For an <code>L</code>-smooth, <code>&mu;</code>-strongly convex function, <code>&kappa; = L / &mu;</code>. A large condition number means highly anisotropic curvature and a harder optimization problem.</li>
              <li><strong>Gradient descent (GD).</strong> Deterministic first-order method using the full gradient at each step.</li>
              <li><strong>Stochastic gradient descent (SGD).</strong> First-order method replacing the full gradient with a random gradient estimate based on one sample or a mini-batch.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Local information is the only scalable information.</strong> In high dimension, plotting or exhaustively searching the objective is impossible. The course therefore starts from derivatives, Taylor expansion, and geometry of level sets.</li>
              <li><strong>The gradient is geometric, not just algebraic.</strong> It points toward the steepest increase and is orthogonal to level sets. This explains why <code>-&nabla;f</code> is the canonical local descent direction.</li>
              <li><strong>Regularity assumptions tell you how trustworthy local information is.</strong> Convexity says tangent information is globally informative from below; smoothness says a quadratic upper bound exists from above; strong convexity adds coercive curvature that prevents flat wandering.</li>
              <li><strong>Conditioning is a speed issue.</strong> Poorly conditioned level sets are elongated: one direction varies quickly, another slowly. Vanilla gradient descent then zig-zags and needs many iterations.</li>
              <li><strong>Machine-learning objectives create scale tension.</strong> When <code>n</code> and <code>d</code> are large, the full gradient can be too expensive. This is the motivation for SGD: accept noise to reduce per-iteration cost.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Core local formulas.</strong></p>
            <div class="formula"><code>&nabla;f(&theta;) = ( &part;f/&part;&theta;<sub>1</sub>, ..., &part;f/&part;&theta;<sub>d</sub> )</code></div>
            <div class="formula"><code>f(&theta;) = f(&theta;<sub>0</sub>) + &lt;&nabla;f(&theta;<sub>0</sub>), &theta; - &theta;<sub>0</sub>&gt; + O(||&theta; - &theta;<sub>0</sub>||<sup>2</sup>)</code></div>
            <div class="formula"><code>f(&theta;) = f(&theta;<sub>0</sub>) + &lt;&nabla;f(&theta;<sub>0</sub>), &theta; - &theta;<sub>0</sub>&gt; + (1/2)(&theta; - &theta;<sub>0</sub>)<sup>T</sup>&nabla;<sup>2</sup>f(&theta;<sub>0</sub>)(&theta; - &theta;<sub>0</sub>) + O(||&theta; - &theta;<sub>0</sub>||<sup>3</sup>)</code></div>
            <p><strong>Regularity inequalities used all course long.</strong></p>
            <div class="formula"><code>Convexity: f(&theta;<sub>0</sub>) + &lt;&nabla;f(&theta;<sub>0</sub>), &theta; - &theta;<sub>0</sub>&gt; &le; f(&theta;)</code></div>
            <div class="formula"><code>Smoothness: f(&theta;) &le; f(&theta;<sub>0</sub>) + &lt;&nabla;f(&theta;<sub>0</sub>), &theta; - &theta;<sub>0</sub>&gt; + (L/2)||&theta; - &theta;<sub>0</sub>||<sup>2</sup></code></div>
            <div class="formula"><code>Strong convexity: f(&theta;<sub>0</sub>) + &lt;&nabla;f(&theta;<sub>0</sub>), &theta; - &theta;<sub>0</sub>&gt; + (&mu;/2)||&theta; - &theta;<sub>0</sub>||<sup>2</sup> &le; f(&theta;)</code></div>
            <p><strong>Gradient descent.</strong></p>
            <div class="formula"><code>&theta;<sub>t+1</sub> = &theta;<sub>t</sub> - &eta; &nabla;f(&theta;<sub>t</sub>)</code></div>
            <p>The lecture gives two justifications for this update. First, it minimizes the first-order Taylor approximation inside a ball around the current point. Second, for an <code>L</code>-smooth function, the update with <code>&eta; = 1/L</code> minimizes the global quadratic upper bound around the current iterate.</p>
            <p><strong>Convergence rates for GD.</strong></p>
            <div class="formula"><code>If f is convex and L-smooth, f(&theta;<sub>t</sub>) - f(&theta;*) &le; ||&theta;<sub>0</sub> - &theta;*||<sup>2</sup> / ( 2 &eta; (1 - &eta;L/2) t )</code></div>
            <div class="formula"><code>With &eta; = 1/L, f(&theta;<sub>t</sub>) - f(&theta;*) &le; (L ||&theta;<sub>0</sub> - &theta;*||<sup>2</sup>) / (2t)</code></div>
            <div class="formula"><code>If f is L-smooth and &mu;-strongly convex, f(&theta;<sub>t</sub>) - f(&theta;*) &le; (L/2)(1 - &eta;&mu;)<sup>t</sup> ||&theta;<sub>0</sub> - &theta;*||<sup>2</sup></code></div>
            <p>The first regime is sublinear: dividing the error by 10 costs roughly 10 times more iterations. The second is linear: each iteration multiplies the error by a contraction factor.</p>
            <p><strong>Stochastic gradient descent.</strong></p>
            <div class="formula"><code>g<sub>t</sub>(&theta;) = (1/b) &sum;<sub>i in I<sub>t</sub></sub> &nabla;f<sub>i</sub>(&theta;), &nbsp; &theta;<sub>t</sub> = &theta;<sub>t-1</sub> - &eta;<sub>t</sub> g<sub>t</sub>(&theta;<sub>t-1</sub>)</code></div>
            <div class="formula"><code>E[g<sub>t</sub>(&theta;<sub>t-1</sub>) | &theta;<sub>t-1</sub>] = &nabla;f(&theta;<sub>t-1</sub>)</code></div>
            <p>On smooth convex objectives, the lecture emphasizes the averaged iterate and the rate <code>O(1 / sqrt(T))</code>, versus <code>O(1 / T)</code> for GD, together with a much cheaper per-iteration cost. The practical conclusion is that SGD is preferred for large-scale ML when moderate precision is enough.</p>
            <div class="formula"><code>GD total complexity for precision &epsilon;: O(nd / &epsilon;), &nbsp; SGD total complexity: O(d / &epsilon;<sup>2</sup>)</code></div>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>Gradient vs Hessian.</strong> The gradient gives direction; the Hessian gives curvature. Later second-order methods depend on this distinction.</li>
              <li><strong>Critical point vs minimizer.</strong> <code>&nabla;f(&theta;)=0</code> is only necessary in general. Convexity plus second-order conditions are what turn local statements into global ones.</li>
              <li><strong>Convex vs strongly convex.</strong> Strong convexity adds uniform curvature. The practical effect is not a cosmetic strengthening: it changes the rate from sublinear to linear.</li>
              <li><strong>GD vs SGD.</strong> GD uses the whole dataset and has stable descent directions; SGD uses noisy cheaper directions and is often better when data are huge or only moderate accuracy is needed.</li>
              <li><strong>Iteration count vs wall-clock cost.</strong> A method with fewer iterations is not automatically cheaper if each iteration is far more expensive.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>A strong answer gives both the update equation and the reason behind it. For gradient descent, that means mentioning the steepest descent interpretation or the first-order/quadratic-upper-bound argument.</li>
              <li>When stating a convergence rate, always attach the assumptions: convexity, smoothness, and strong convexity are not interchangeable.</li>
              <li>For conditioning, do not just define <code>&kappa;</code>. Explain that large <code>&kappa;</code> means one direction is much flatter than another, which slows first-order methods.</li>
              <li>For GD versus SGD, compare three things: convergence rate, per-iteration complexity, and the accuracy regime where one becomes preferable to the other.</li>
              <li>Easy mistake to avoid: talking about SGD as if it were always better. The lecture's conclusion is conditional, not absolute.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam directly targets this chapter's material: define SGD, justify the gradient descent direction, explain the assumption needed for consistency, compute how rates scale over more iterations, define conditioning, and compare GD with SGD at different target precisions.</p>
            <p>To answer well, state the update, state the assumption class, and then interpret the rate. The exam style rewards short but complete reasoning chains more than isolated formulas.</p>
            """
        ),
        "sources": [
            {
                "lecture": "Optimization Lecture 1",
                "pdf": "APM52445_Optimization_2026_Lect1_annot.pdf",
                "slides": "17-24",
                "topics": "From supervised machine learning to optimization, ERM motivation, optimization challenges.",
            },
            {
                "lecture": "Optimization Lecture 1",
                "pdf": "APM52445_Optimization_2026_Lect1_annot.pdf",
                "slides": "30-56",
                "topics": "Gradients, Hessians, Taylor expansion, level sets, optimality conditions, convexity, smoothness, strong convexity, conditioning.",
            },
            {
                "lecture": "Optimization Lecture 2",
                "pdf": "APM52445-Optimization-Lect2.pdf",
                "slides": "4-17",
                "topics": "Gradient descent intuition, grounded formulations, convex and strongly convex convergence rates.",
            },
            {
                "lecture": "Optimization Lecture 2",
                "pdf": "APM52445-Optimization-Lect2.pdf",
                "slides": "18-33",
                "topics": "SGD motivation, unbiased gradient oracle, averaged iterate, smooth-convex rate, GD versus SGD tradeoffs.",
            },
        ],
    },
    {
        "slug": "02-deep-learning-foundations",
        "label": "DL Foundations",
        "title": "Deep Learning Foundations",
        "overview": compact(
            """
            <p>This chapter covers the deep-learning foundations introduced before the specialized architecture lectures: the supervised learning framework, loss and risk, Bayes predictors, validation, the historical perceptron, multilayer neural networks, logistic regression, multiclass outputs, and backpropagation.</p>
            <p>It matters because the rest of the deep-learning material assumes you already know what a neuron computes, how a neural network is written layer by layer, and why backpropagation is the key computational ingredient rather than an optimizer by itself.</p>
            <p>The course's path is deliberate: start from simple predictors, understand why the perceptron is historically important but limited, replace the hard threshold by smoother surrogates such as sigmoid and logistic loss, then scale to multilayer networks with backpropagation.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Supervised learning setup.</strong> Data are pairs <code>(X, Y)</code> drawn i.i.d. from an unknown distribution <code>D</code>, with training set <code>D<sub>n</sub> = {(X<sub>1</sub>, Y<sub>1</sub>), ..., (X<sub>n</sub>, Y<sub>n</sub>)}</code>.</li>
              <li><strong>Predictor.</strong> A function <code>f : X -&gt; Y</code> chosen from a class <code>F</code>.</li>
              <li><strong>Loss.</strong> <code>&ell;(Y, f(X))</code> measures prediction quality for one example.</li>
              <li><strong>Risk.</strong> <code>R(f) = E[&ell;(Y, f(X))]</code>, the expected loss on a fresh sample from the data distribution.</li>
              <li><strong>Bayes predictor.</strong> The predictor <code>f*</code> minimizing the conditional expected loss for each input <code>x</code>.</li>
              <li><strong>Neuron.</strong> A unit computing a weighted sum of inputs, adding a bias, then applying an activation function.</li>
              <li><strong>Perceptron.</strong> A binary classifier using the step activation <code>1<sub>z &gt; 0</sub></code> on an affine score.</li>
              <li><strong>Logistic regression.</strong> Binary classification model using a sigmoid output and logistic/cross-entropy loss.</li>
              <li><strong>Backpropagation.</strong> Efficient recursive computation of gradients in a layered network by reusing intermediate chain-rule terms.</li>
              <li><strong>Multiclass logistic regression.</strong> Softmax-based generalization assigning one score vector and one probability distribution over classes.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Learning is defined through loss, not through intuition alone.</strong> The lectures insist that "good predictor" only becomes meaningful after choosing a loss and hence a risk.</li>
              <li><strong>The Bayes predictor is a reference point, not a trainable object.</strong> It is the theoretical best rule for the chosen loss, but it depends on the unknown data distribution.</li>
              <li><strong>The perceptron is historically foundational but practically too rigid.</strong> It assumes a linear decision boundary and separable data, which the lecture explicitly treats as too restrictive.</li>
              <li><strong>Going deep means composing affine maps and nonlinearities.</strong> Once one hidden layer is allowed, the network can represent functions a single perceptron cannot, such as XOR-style logic.</li>
              <li><strong>Backpropagation is an efficiency breakthrough.</strong> The point is not just that chain rule works, but that it can be organized so the whole gradient is computed in one forward/backward sweep instead of one pass per parameter.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Learning framework.</strong></p>
            <div class="formula"><code>R(f) = E[ &ell;(Y, f(X)) ]</code></div>
            <div class="formula"><code>0-1 loss: &ell;(Y, f(X)) = 1<sub>Y != f(X)</sub>, &nbsp; quadratic loss: &ell;(Y, f(X)) = |Y - f(X)|<sup>2</sup></code></div>
            <div class="formula"><code>Bayes predictor: f*(x) in argmin<sub>p in Y</sub> E[ &ell;(Y, p) | X = x ]</code></div>
            <div class="formula"><code>For binary 0-1 classification: f*(X) = +1 if P(Y=+1 | X) &ge; 1/2, otherwise -1</code></div>
            <div class="formula"><code>For quadratic regression: f*(X) = E[Y | X]</code></div>
            <p><strong>Neuron and perceptron.</strong></p>
            <div class="formula"><code>a = &sigma;( &sum;<sub>j=1</sub><sup>d</sup> w<sub>j</sub>x<sub>j</sub> + b )</code></div>
            <div class="formula"><code>&sigma;(z) = 1<sub>z &gt; 0</sub></code></div>
            <div class="formula"><code>Objective in perceptron notation: y<sub>i</sub> &lt; w~, x~<sub>i</sub> &gt; &ge; 0</code></div>
            <div class="formula"><code>Perceptron update: if y<sub>i</sub> &lt; w~, x~<sub>i</sub> &gt; &le; 0, then w~ &larr; w~ + y<sub>i</sub>x~<sub>i</sub></code></div>
            <div class="formula"><code>Perceptron surrogate loss: &ell;<sub>i</sub>(w~) = max(0, -y<sub>i</sub>&lt;w~, x~<sub>i</sub>&gt;)</code></div>
            <p>The lecture derives a finite-update bound in the separable case: if the margin is <code>&gamma;</code> and the inputs are bounded by <code>R</code>, the number of effective updates is bounded by <code>(1 + R<sup>2</sup>) / &gamma;<sup>2</sup></code>.</p>
            <p><strong>Logistic regression.</strong></p>
            <div class="formula"><code>&sigma;(z) = 1 / (1 + e<sup>-z</sup>)</code></div>
            <div class="formula"><code>logistic loss: &ell;(y, y^) = log(1 + exp(-y y^))</code></div>
            <div class="formula"><code>min<sub>w,b</sub> (1/n) &sum;<sub>i=1</sub><sup>n</sup> log(1 + exp(-y<sub>i</sub>(&lt;w, x<sub>i</sub>&gt; + b)))</code></div>
            <div class="formula"><code>P(Y = 1 | X = x) = 1 / (1 + exp(-&lt;w, x&gt; - b))</code></div>
            <p><strong>Layered neural network notation.</strong></p>
            <div class="formula"><code>z<sup>(k)</sup> = W<sup>(k)</sup>a<sup>(k-1)</sup> + b<sup>(k)</sup>, &nbsp; a<sup>(k)</sup> = &sigma;( z<sup>(k)</sup> )</code></div>
            <p><strong>Backpropagation equations.</strong></p>
            <div class="formula"><code>&delta;<sup>(L)</sup> = &sigma;'(z<sup>(L)</sup>) &odot; (&part;&ell;/&part;a)(y, a<sup>(L)</sup>)</code></div>
            <div class="formula"><code>&delta;<sup>(k)</sup> = (W<sup>(k+1)</sup>)<sup>T</sup>&delta;<sup>(k+1)</sup> &odot; &sigma;'(z<sup>(k)</sup>)</code></div>
            <div class="formula"><code>&part;C / &part;b<sup>(k)</sup><sub>j</sub> = &delta;<sup>(k)</sup><sub>j</sub>, &nbsp; &part;C / &part;w<sup>(k)</sup><sub>i,j</sub> = a<sup>(k-1)</sup><sub>j</sub> &delta;<sup>(k)</sup><sub>i</sub></code></div>
            <p><strong>Training loop.</strong> Initialize weights and biases randomly, run feedforward on the batch, compute the batch loss, run backpropagation from the last layer to the first, then update parameters with a gradient-based optimizer.</p>
            <p><strong>Multiclass outputs.</strong></p>
            <div class="formula"><code>P(Y = y | X = x) = exp(&lt;w~<sub>y</sub>, x&gt;) / &sum;<sub>k=1</sub><sup>K</sup> exp(&lt;w~<sub>k</sub>, x&gt;)</code></div>
            <div class="formula"><code>- log-likelihood = - &sum;<sub>i=1</sub><sup>n</sup> log P(Y = y<sub>i</sub> | X = x<sub>i</sub>)</code></div>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>Loss vs risk.</strong> Loss is per-sample; risk is the average over the unknown data distribution.</li>
              <li><strong>Perceptron vs logistic regression.</strong> The perceptron uses a hard threshold and linear separability assumptions; logistic regression uses a probabilistic sigmoid model and a smooth optimization objective.</li>
              <li><strong>Backpropagation vs optimization.</strong> Backpropagation computes gradients; GD, SGD, Adam, and so on use those gradients to update parameters.</li>
              <li><strong>Binary sigmoid vs multiclass softmax.</strong> A binary task maps naturally to one sigmoid probability; a multiclass task needs a normalized vector over classes.</li>
              <li><strong>Validation vs test.</strong> Validation is for model choice; test is the final assessment and must not be used as a tuning signal.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>For a neuron, always say all three components: weighted sum, bias, activation.</li>
              <li>For the perceptron algorithm, give the update equation and say when it is triggered. Also say clearly that the algorithm is limited to a single linear threshold unit and separable data.</li>
              <li>For backpropagation, mention the naive alternative: computing each gradient coordinate separately would require a number of passes proportional to the number of parameters.</li>
              <li>For output-layer questions, tie the answer to the task: linear for regression, sigmoid for binary classification, softmax for multiclass classification.</li>
              <li>A common incomplete answer is to write formulas without explaining what quantity is being predicted or minimized.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam heavily targets this chapter: neuron operation, perceptron update, input/output layer choice, why backpropagation improves on a naive gradient computation, why perceptron does not train deep networks, and the exact role of the activation function.</p>
            <p>The safest exam strategy is to answer in a sentence-first format: define the object, write the key equation, then state the limitation or interpretation.</p>
            """
        ),
        "sources": [
            {
                "lecture": "Deep Learning Lecture 1",
                "pdf": "2026_DL_1.pdf",
                "slides": "8-13",
                "topics": "Supervised learning framework, losses, risk, Bayes predictor, validation.",
            },
            {
                "lecture": "Deep Learning Lecture 1",
                "pdf": "2026_DL_1.pdf",
                "slides": "29-42",
                "topics": "Neuron, perceptron, perceptron algorithm, convergence, limits.",
            },
            {
                "lecture": "Deep Learning Lecture 1",
                "pdf": "2026_DL_1.pdf",
                "slides": "56-63",
                "topics": "One hidden layer, logistic regression, relation to smooth classification losses.",
            },
            {
                "lecture": "Deep Learning Lecture 1",
                "pdf": "2026_DL_1.pdf",
                "slides": "71-81",
                "topics": "Backpropagation equations and feedforward/backprop training loop.",
            },
            {
                "lecture": "Deep Learning Lecture 1",
                "pdf": "2026_DL_1.pdf",
                "slides": "84-86",
                "topics": "Multiclass logistic regression via maximum likelihood.",
            },
        ],
    },
    {
        "slug": "03-optimization-extensions-i",
        "label": "Optimization Extensions I",
        "title": "Optimization Extensions I: Acceleration, Variance Reduction, and Newton-Type Methods",
        "overview": compact(
            """
            <p>This chapter studies the first major upgrades to GD and SGD. The lecture sequence moves from momentum-based acceleration, to variance-reduced stochastic methods for finite sums, to second-order and quasi-second-order methods.</p>
            <p>It matters because the course repeatedly asks the same meta-question: which weakness of the baseline method is being corrected? Momentum addresses poor conditioning and directional inertia. Variance reduction addresses the noise floor of SGD. Newton-type methods address curvature directly.</p>
            <p>These methods are not presented as an unstructured list. They form a taxonomy: first-order deterministic, first-order stochastic, accelerated, variance-reduced, second-order, and quasi-Newton. The exam expects you to recognize these categories and explain the benefit and drawback of each.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Momentum / Heavy Ball (HB).</strong> Add a fraction of the previous displacement to the current gradient step.</li>
              <li><strong>Nesterov accelerated gradient (NAG).</strong> Apply the momentum shift first, then compute the gradient at the look-ahead point.</li>
              <li><strong>Variance-reduced methods.</strong> Stochastic methods for finite-sum objectives that reuse past gradient information to reduce gradient noise.</li>
              <li><strong>SAG.</strong> Stochastic Average Gradient: stores one past gradient per data point and uses their average.</li>
              <li><strong>SVRG.</strong> Stochastic Variance Reduced Gradient: alternates outer loops computing a full gradient at an anchor point and inner-loop corrections around that anchor.</li>
              <li><strong>Newton method.</strong> Second-order method using the inverse Hessian times the gradient.</li>
              <li><strong>Quasi-Newton method.</strong> Approximate the Newton direction using only first-order information and low-rank Hessian approximations.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Acceleration is about memory of direction.</strong> If successive gradients point roughly the same way, throwing away past motion is wasteful. Momentum methods retain this consistency and can traverse badly conditioned valleys faster.</li>
              <li><strong>NAG is more than "momentum with a different name".</strong> The lecture emphasizes the look-ahead point: the gradient is evaluated after the momentum move, which produces the stronger theoretical guarantees.</li>
              <li><strong>Variance reduction tries to get the best of GD and SGD.</strong> The objective is to keep cheap iterations while removing the persistent noise that prevents high-accuracy convergence for vanilla SGD.</li>
              <li><strong>Second-order methods use curvature rather than just slope.</strong> Newton's direction minimizes the local quadratic model, not just the linear approximation.</li>
              <li><strong>Quasi-Newton methods are compromise methods.</strong> They give up exact Hessians to reduce cost from cubic to quadratic in the dimension while still mimicking curvature.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Heavy Ball / Polyak momentum.</strong></p>
            <div class="formula"><code>&theta;<sub>t+1</sub> = &theta;<sub>t</sub> - &eta;<sub>t</sub>&nabla;f(&theta;<sub>t</sub>) + &beta;<sub>t</sub>(&theta;<sub>t</sub> - &theta;<sub>t-1</sub>)</code></div>
            <p><strong>Nesterov accelerated gradient.</strong></p>
            <div class="formula"><code>&zeta;<sub>t</sub> = &theta;<sub>t</sub> + &beta;<sub>t</sub>(&theta;<sub>t</sub> - &theta;<sub>t-1</sub>)</code></div>
            <div class="formula"><code>&theta;<sub>t+1</sub> = &zeta;<sub>t</sub> - &eta;<sub>t</sub>&nabla;f(&zeta;<sub>t</sub>)</code></div>
            <p><strong>NAG rates highlighted in the lecture.</strong></p>
            <div class="formula"><code>If f is L-smooth and convex, with &eta; &le; 1/L and &beta;<sub>t+1</sub> = t / (t + 3), then f(&theta;<sub>t</sub>) - f(&theta;*) &le; 2||&theta;<sub>0</sub> - &theta;*||<sup>2</sup> / (&eta;(t+1)<sup>2</sup>)</code></div>
            <div class="formula"><code>If f is L-smooth and &mu;-strongly convex, choose &eta; = 1/L and &beta; = (1 - sqrt(&mu;/L)) / (1 + sqrt(&mu;/L)); then the rate improves to a linear contraction in sqrt(&mu;/L)</code></div>
            <p><strong>Variance reduction for finite sums.</strong></p>
            <div class="formula"><code>f(&theta;) = (1/n) &sum;<sub>i=1</sub><sup>n</sup> f<sub>i</sub>(&theta;)</code></div>
            <div class="formula"><code>SAG update: &theta;<sub>t+1</sub> = &theta;<sub>t</sub> - (&eta;/n) &sum;<sub>i=1</sub><sup>n</sup> g<sub>i,t</sub></code></div>
            <p>Each <code>g<sub>i,t</sub></code> is the latest stored gradient for sample <code>i</code>. The update cost is SGD-like, but memory is <code>O(nd)</code>.</p>
            <div class="formula"><code>SVRG inner update: &theta;<sub>t,k+1</sub> = &theta;<sub>t,k</sub> - &eta;( &nabla;f<sub>i</sub>(&theta;<sub>t,k</sub>) - &nabla;f<sub>i</sub>(&theta;<sub>t,0</sub>) + &nabla;f(&theta;<sub>t,0</sub>) )</code></div>
            <p>SVRG reduces memory to <code>O(d)</code>, but every inner step uses two sample gradients plus the periodically recomputed full gradient at the anchor point.</p>
            <div class="formula"><code>SAGA theorem slide: E[f(&theta;<sub>T</sub>) - f(&theta;*)] contracts geometrically under L-smoothness and &mu;-strong convexity with constant step size</code></div>
            <p><strong>Newton method.</strong></p>
            <div class="formula"><code>&theta;<sub>t+1</sub> = &theta;<sub>t</sub> - ( &nabla;<sup>2</sup>f(&theta;<sub>t</sub>) )<sup>-1</sup>&nabla;f(&theta;<sub>t</sub>)</code></div>
            <p>The lecture interprets this as the exact minimizer of the local quadratic approximation. On quadratic functions, this approximation is exact everywhere, so Newton reaches the minimizer in one step from any starting point when the Hessian is invertible and positive definite.</p>
            <div class="formula"><code>If f(&theta;) = (1/2)&theta;<sup>T</sup>A&theta; + b<sup>T</sup>&theta; + c, then &theta;* = -A<sup>-1</sup>b and Newton produces &theta;<sub>1</sub> = &theta;*</code></div>
            <p>Near a solution of a smooth strongly convex function with Lipschitz Hessian, Newton has local quadratic convergence: the error is essentially squared at each step.</p>
            <p><strong>Quasi-Newton logic.</strong></p>
            <div class="formula"><code>&theta;<sub>t</sub> = &theta;<sub>t-1</sub> - &eta;<sub>t-1</sub>B<sub>t-1</sub><sup>-1</sup>&nabla;f(&theta;<sub>t-1</sub>)</code></div>
            <div class="formula"><code>Secant condition: B<sub>t</sub>(&theta;<sub>t</sub> - &theta;<sub>t-1</sub>) = &nabla;f(&theta;<sub>t</sub>) - &nabla;f(&theta;<sub>t-1</sub>)</code></div>
            <p>This is the key idea behind BFGS and its limited-memory forms: mimic curvature using gradient differences, not explicit Hessians.</p>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>Heavy Ball vs NAG.</strong> Both use momentum; NAG evaluates the gradient at the look-ahead point and is the one with the clean acceleration theory emphasized in the lecture.</li>
              <li><strong>SAG vs SVRG.</strong> SAG stores many gradients and is memory-heavy; SVRG stores little but pays an extra gradient-evaluation cost and has an extra loop-length hyperparameter.</li>
              <li><strong>Second-order vs quasi-Newton.</strong> Newton is genuinely second-order because it uses the Hessian. Quasi-Newton is formally first-order because curvature is only approximated from gradient history.</li>
              <li><strong>Acceleration vs variance reduction.</strong> Acceleration combats bad conditioning; variance reduction combats stochastic noise in finite sums. They solve different bottlenecks.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>When asked about Nesterov, say why it is accelerated: the rate improves from <code>1/t</code> to <code>1/t<sup>2</sup></code> in the smooth convex case.</li>
              <li>When asked about variance reduction, the core phrase is "reuse past gradient information to reduce variance while keeping stochastic-style updates".</li>
              <li>For SAG versus SVRG, the safest contrast is memory cost versus per-step computation cost.</li>
              <li>For Newton, always write the inverse Hessian update and mention the one-step convergence on quadratics.</li>
              <li>Do not call quasi-Newton second-order in the strict sense used in the lecture summary slide.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam asks for the intuition behind Nesterov acceleration, for a variance-reduced method and its idea, for the specific SAG versus SVRG tradeoff, and for Newton's update together with its behavior on quadratic objectives.</p>
            <p>This chapter therefore needs both equations and short qualitative summaries: what information is reused, what cost is added, and what bottleneck is being fixed.</p>
            """
        ),
        "sources": [
            {
                "lecture": "Optimization Lecture 2",
                "pdf": "APM52445-Optimization-Lect2.pdf",
                "slides": "36-46",
                "topics": "Momentum, Heavy Ball, Nesterov acceleration, accelerated rates and interpretation.",
            },
            {
                "lecture": "Optimization Lecture 2",
                "pdf": "APM52445-Optimization-Lect2.pdf",
                "slides": "47-58",
                "topics": "Variance reduction motivation, SAG, SVRG, theoretical comparison and hyperparameters.",
            },
            {
                "lecture": "Optimization Lecture 2",
                "pdf": "APM52445-Optimization-Lect2.pdf",
                "slides": "59-70",
                "topics": "Newton method, local quadratic model, quadratics, quasi-Newton and BFGS summary.",
            },
            {
                "lecture": "Optimization Lecture 3",
                "pdf": "APM52445-Optimization-Lect3.pdf",
                "slides": "10-46",
                "topics": "Recap and complementary insight on acceleration, second-order methods, and variance reduction.",
            },
        ],
    },
    {
        "slug": "04-deep-learning-training-hyperparameters-and-regularization",
        "label": "DL Training and Regularization",
        "title": "Deep Learning Training, Hyperparameters, and Regularization",
        "overview": compact(
            """
            <p>This chapter moves from the bare existence of neural networks to the practical question of making them train and generalize well. The lecture revisits features and backpropagation, then studies design choices: number of layers, activation functions, output units, losses, initialization, validation, and explicit regularization methods.</p>
            <p>It matters because many exam questions in the sample final are not about deriving a network from scratch but about choosing sensible ingredients, explaining why some pairings work and others fail, and naming ways to control overfitting.</p>
            <p>The central theme is compatibility: task type, output layer, loss, activation, initialization, and regularization all have to fit together. A lot of weak exam answers come from naming a technique without tying it back to the objective it solves.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Hyperparameters.</strong> Architectural and optimization choices not learned directly by gradient descent, such as number of layers, number of neurons, learning-rate schedule, or regularization strength.</li>
              <li><strong>Activation function.</strong> Nonlinearity applied after an affine transformation; examples in the lecture are step, sigmoid, tanh, ReLU, PReLU, ELU, maxout, and Swish.</li>
              <li><strong>Dead neuron.</strong> A ReLU unit that outputs zero and stays inactive, making optimization harder.</li>
              <li><strong>Output unit.</strong> The last-layer transformation matching the target type: linear, sigmoid, or softmax in the course material.</li>
              <li><strong>Cross-entropy / negative log-likelihood.</strong> Classification loss comparing the predicted probability distribution to the empirical label distribution.</li>
              <li><strong>Bias-variance decomposition.</strong> Error split into squared bias plus variance, with an extra noise term for prediction against noisy targets.</li>
              <li><strong>Penalization.</strong> Add a complexity term to the training objective, typically only on weights in neural networks.</li>
              <li><strong>Ridge / LASSO.</strong> <code>&ell;<sub>2</sub></code> and <code>&ell;<sub>1</sub></code> penalties, respectively.</li>
              <li><strong>Dropout.</strong> Randomly remove units during training and rescale at prediction time.</li>
              <li><strong>Batch normalization.</strong> Normalize activations within a batch, then learn affine parameters to restore flexible representations.</li>
              <li><strong>Early stopping.</strong> Return the parameter values with lowest validation error instead of the latest iterate.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Architecture choice is mostly empirical in the lecture.</strong> There is no universal rule for the number of layers or neurons; the recommended strategy is task-driven experimentation, pruning, and comparison.</li>
              <li><strong>Activation tradeoffs are optimization tradeoffs.</strong> Step units are unusable because their gradient is zero almost everywhere; sigmoid and tanh saturate; ReLU is cheap and often faster but can die; newer variants modify the negative side.</li>
              <li><strong>The output layer must encode the semantics of the target.</strong> Regression is not a classification problem with the wrong activation, and multiclass classification is not just many independent sigmoids in the lecture treatment.</li>
              <li><strong>Initialization is about breaking symmetry without destroying optimization.</strong> Setting all weights equal makes neurons within a layer behave identically and wastes the architecture.</li>
              <li><strong>Regularization is a family, not one technique.</strong> Penalization, validation-based model choice, dropout, batch normalization, and early stopping all target overfitting from different angles.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Activation functions emphasized in the lecture.</strong></p>
            <div class="formula"><code>Step: &sigma;(x) = 1<sub>x &gt; 0</sub></code></div>
            <div class="formula"><code>Sigmoid: &sigma;(x) = exp(x) / (1 + exp(x))</code></div>
            <div class="formula"><code>Tanh: tanh(x) = (exp(x) - exp(-x)) / (exp(x) + exp(-x))</code></div>
            <div class="formula"><code>ReLU: max(0, x)</code></div>
            <div class="formula"><code>PReLU / Leaky ReLU: max(&alpha;x, x)</code></div>
            <div class="formula"><code>ELU: x if x &ge; 0, otherwise &alpha;(exp(x) - 1)</code></div>
            <div class="formula"><code>Swish: x exp(&beta;x) / (1 + exp(&beta;x))</code></div>
            <p>The lecture conclusion slide is pragmatic: prefer ReLU or Swish, test Leaky ReLU / maxout / ELU, possibly try tanh, and generally avoid sigmoid in hidden layers.</p>
            <p><strong>Output layers.</strong></p>
            <div class="formula"><code>Linear output: y^ = W<sup>(L)</sup>z<sup>(L-1)</sup> + b<sup>(L)</sup></code></div>
            <div class="formula"><code>Sigmoid output: P(y^ = 1 | z<sup>(L-1)</sup>) = &sigma;( z<sup>(L-1)</sup> )</code></div>
            <div class="formula"><code>Softmax: P(y^ = i | z) = exp(z<sub>i</sub>) / &sum;<sub>k=1</sub><sup>K</sup> exp(z<sub>k</sub>)</code></div>
            <p><strong>Losses.</strong></p>
            <div class="formula"><code>MSE = (1/n) &sum; (Y<sub>i</sub> - f<sub>&theta;</sub>(X<sub>i</sub>))<sup>2</sup></code></div>
            <div class="formula"><code>MAE = (1/n) &sum; |Y<sub>i</sub> - f<sub>&theta;</sub>(X<sub>i</sub>)|</code></div>
            <div class="formula"><code>Cross-entropy: &ell;(y<sub>i</sub>, f<sub>&theta;</sub>(x<sub>i</sub>)) = -log( [ f<sub>&theta;</sub>(x<sub>i</sub>) ]<sub>y<sub>i</sub></sub> )</code></div>
            <div class="formula"><code>Classification losses shown side by side: 0-1, quadratic, logistic, hinge</code></div>
            <p>The lecture explicitly warns that MSE should not be used with softmax output units.</p>
            <p><strong>Bias-variance decomposition.</strong></p>
            <div class="formula"><code>E[(f^<sub>&theta;</sub>(x) - f(x))<sup>2</sup>] = (E[f^<sub>&theta;</sub>(x)] - f(x))<sup>2</sup> + E[(f^<sub>&theta;</sub>(x) - E[f^<sub>&theta;</sub>(x)])<sup>2</sup>]</code></div>
            <p><strong>Penalization.</strong></p>
            <div class="formula"><code>min<sub>&theta;</sub> L(&theta;, X, y) + &lambda; pen(&theta;)</code></div>
            <div class="formula"><code>Ridge: pen(&theta;) = ||&theta;||<sub>2</sub><sup>2</sup>, &nbsp; LASSO: pen(&theta;) = ||&theta;||<sub>1</sub></code></div>
            <div class="formula"><code>Ridge closed form: &theta;^<sub>&lambda;,2</sub> = (X<sup>T</sup>X + &lambda;I)<sup>-1</sup>X<sup>T</sup>Y</code></div>
            <div class="formula"><code>LASSO on orthonormal design: &theta;^<sub>&lambda;,1,j</sub> = (X<sub>:,j</sub><sup>T</sup>Y) (1 - &lambda; / (2|X<sub>:,j</sub><sup>T</sup>Y|))<sub>+</sub></code></div>
            <p><strong>Dropout algorithm.</strong></p>
            <p>For each mini-batch, sample Bernoulli masks for hidden and possibly input units, run forward and backward passes on the masked network, average the gradients, then update. At prediction time, use all units with weights multiplied by the probability of being kept.</p>
            <p><strong>Batch normalization.</strong></p>
            <div class="formula"><code>&mu;<sup>(k)</sup><sub>B</sub> = (1/m) &sum;<sub>i=1</sub><sup>m</sup> a<sup>(k)</sup><sub>i</sub></code></div>
            <div class="formula"><code>&sigma;<sup>2</sup><sub>B,k</sub> = (1/m) &sum;<sub>i=1</sub><sup>m</sup> (a<sup>(k)</sup><sub>i</sub> - &mu;<sup>(k)</sup><sub>B</sub>)<sup>2</sup></code></div>
            <div class="formula"><code>a^<sup>(k)</sup><sub>i</sub> = ( a<sup>(k)</sup><sub>i</sub> - &mu;<sup>(k)</sup><sub>B</sub> ) / sqrt( &sigma;<sup>2</sup><sub>B,k</sub> + &epsilon; )</code></div>
            <div class="formula"><code>z<sup>(k)</sup><sub>i</sub> = &gamma;<sup>(k)</sup> a^<sup>(k)</sup><sub>i</sub> + &beta;<sup>(k)</sup></code></div>
            <p><strong>Early stopping algorithm.</strong> Keep the parameter vector with lowest validation error, stop after a patience budget of repeated non-improvements, and return the best stored iterate rather than the last one.</p>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>ReLU vs sigmoid/tanh.</strong> ReLU avoids positive-side saturation and is cheap, but can die on the negative side. Sigmoid and tanh saturate and can create vanishing gradients.</li>
              <li><strong>Output unit vs loss.</strong> Regression naturally pairs with linear outputs and MSE/MAE; binary classification with sigmoid and cross-entropy; multiclass classification with softmax and cross-entropy.</li>
              <li><strong>Ridge vs LASSO.</strong> Ridge shrinks continuously and reduces variance; LASSO can create sparsity but has no closed form in general.</li>
              <li><strong>Dropout vs batch normalization.</strong> Dropout injects stochastic masking; batch normalization rescales activations and often reduces sensitivity to initialization and learning rate.</li>
              <li><strong>Validation vs early stopping.</strong> Validation measures generalization for model choice; early stopping uses validation dynamics to stop training and keep the best iterate.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>When asked about ReLU, mention both its benefit and its drawback. The lecture's exam-ready language is: cheap to compute, no saturation toward <code>+infinity</code>, but dead neurons can occur.</li>
              <li>For 0-1 loss, the key exam point is not "bad in practice" but "cannot be used to train with gradient-based methods because the derivative is zero almost everywhere".</li>
              <li>For dropout, distinguish training time from prediction time. This is one of the easiest places to lose precision.</li>
              <li>For regularization questions, do not list only penalization. The lectures explicitly present validation, penalization, dropout, batch normalization, and early stopping as distinct tools.</li>
              <li>For architecture-choice questions, say there is no universal formula and that the lecture recommends empirical task-driven tuning.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam uses this chapter's material repeatedly: ReLU pros and cons, why 0-1 loss is unusable for training, detailed dropout procedure, four regularization techniques, and output-layer choices.</p>
            <p>A strong answer links each design choice to its practical purpose: trainability, numerical stability, generalization, or task compatibility.</p>
            """
        ),
        "sources": [
            {
                "lecture": "Deep Learning Lecture 2",
                "pdf": "2026_DL_2.pdf",
                "slides": "31-59",
                "topics": "Hidden-layer size, activation functions, output units, classification losses, cross-entropy.",
            },
            {
                "lecture": "Deep Learning Lecture 2",
                "pdf": "2026_DL_2.pdf",
                "slides": "62-73",
                "topics": "Weight initialization, overfitting, bias-variance decomposition.",
            },
            {
                "lecture": "Deep Learning Lecture 2",
                "pdf": "2026_DL_2.pdf",
                "slides": "77-90",
                "topics": "Validation, penalization, ridge regression, LASSO, sparsity.",
            },
            {
                "lecture": "Deep Learning Lecture 2",
                "pdf": "2026_DL_2.pdf",
                "slides": "92-108",
                "topics": "Dropout, batch normalization, early stopping, additional overfitting countermeasures.",
            },
        ],
    },
    {
        "slug": "05-convolutional-neural-networks",
        "label": "CNNs",
        "title": "Convolutional Neural Networks",
        "overview": compact(
            """
            <p>This chapter focuses on CNNs as the image-oriented extension of the basic neural-network toolbox. The lecture covers convolution and pooling layers, preprocessing, the specific role of weight sharing, CNN backpropagation, example networks, and a gallery of major architectures from LeNet to ResNet.</p>
            <p>It matters because the course uses CNNs as the canonical answer to image classification. The lecture repeatedly contrasts them with fully connected MLPs to explain why architectural bias matters.</p>
            <p>The main idea is structural efficiency: instead of learning a different weight for every pixel-to-neuron connection, a CNN learns small filters reused across the image, thereby encoding locality and approximate translation invariance.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Convolution layer.</strong> Layer that applies learnable filters or kernels across spatial positions instead of using dense all-to-all connections.</li>
              <li><strong>Kernel / filter.</strong> Small learnable tensor slid across the input to produce one feature map.</li>
              <li><strong>Feature map.</strong> Activation map produced by one filter.</li>
              <li><strong>Stride.</strong> Number of pixels by which the filter is shifted horizontally and vertically.</li>
              <li><strong>Zero-padding.</strong> Border extension by zeros to control output size.</li>
              <li><strong>Pooling layer.</strong> Layer that summarizes local neighborhoods independently in each depth slice and reduces spatial resolution.</li>
              <li><strong>Max-pooling.</strong> Pooling operation keeping the maximum value in each pooling window.</li>
              <li><strong>Weight sharing.</strong> Reusing the same kernel coefficients at every spatial location.</li>
              <li><strong>Sparse connectivity.</strong> Each output neuron sees only a local receptive field rather than the entire input.</li>
              <li><strong>Flatten layer.</strong> Reshape operation converting feature maps into a vector before dense layers; it has no trainable parameters.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Why not a plain MLP for images?</strong> The lecture's answer is that dense networks ignore the spatial structure of the image and cannot efficiently detect the same pattern at different locations without exploding the number of parameters.</li>
              <li><strong>Convolution uses the right inductive bias.</strong> The same small transformation is applied everywhere, which is appropriate when meaningful features such as edges or motifs can appear anywhere in the image.</li>
              <li><strong>Pooling trades exact position for robust presence detection.</strong> If a small translation happens in the input, max-pooling often leaves the pooled representation almost unchanged.</li>
              <li><strong>CNN backpropagation is conceptually the same as MLP backpropagation.</strong> The main change is that one parameter influences many spatial positions because of weight sharing.</li>
              <li><strong>Architecture history is presented as a sequence of design ideas.</strong> LeNet introduces the classical stack, AlexNet scales it up with ReLU and GPU training, ZFNet uses visualization to improve the design, GoogLeNet reduces parameters with <code>1x1</code> convolutions, and ResNet fixes optimization depth issues with shortcut connections.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Convolution formulas.</strong></p>
            <div class="formula"><code>O(i, j) = (I * K)(i, j) = &sum;<sub>k</sub>&sum;<sub>l</sub> I(i + k, j + l) K(k, l)</code></div>
            <div class="formula"><code>RGB / depth-aware convolution: O(i, j) = &sum;<sub>k</sub>&sum;<sub>l</sub>&sum;<sub>c</sub> I(i + k, j + l, c) K(k, l, c)</code></div>
            <p>The lecture stresses that kernels are small in width and height but extend through the full input depth. This is the key difference between spatial locality and channel completeness.</p>
            <p><strong>Main hyperparameters of a convolutional layer.</strong></p>
            <ul>
              <li>Kernel size, typically <code>3x3</code> or <code>5x5</code>.</li>
              <li>Number of filters / output depth.</li>
              <li>Stride, usually <code>1</code> and occasionally <code>2</code>.</li>
              <li>Zero-padding, often chosen so input and output widths match.</li>
            </ul>
            <p><strong>Pooling.</strong></p>
            <p>The lecture uses spatial extent <code>F</code> and stride <code>S</code>, usually <code>F = S = 2</code>. Pooling operates independently on each feature map and has no trainable parameters.</p>
            <p><strong>Why convolution beats dense layers on images.</strong></p>
            <ul>
              <li>Same transformation everywhere -> translation-aware feature detection.</li>
              <li>Far fewer parameters -> regularization, lower memory cost, better statistical efficiency, faster computation.</li>
              <li>Sparse local connections instead of dense global ones.</li>
            </ul>
            <p><strong>Typical CNN pipeline.</strong> Convolution -> activation -> pooling -> repeated feature extraction -> flatten -> fully connected classifier.</p>
            <p><strong>Data processing.</strong></p>
            <p>The lecture recommends channel-wise centering and normalization, plus data augmentation through sampling, translation, mirroring, rotation, and photometric transformations. Noise injection is also discussed as a regularization device.</p>
            <p><strong>Architectures explicitly covered.</strong></p>
            <ul>
              <li><strong>LeNet.</strong> Early conv-pool stack with average pooling and carefully structured partial connections in deeper conv layers.</li>
              <li><strong>AlexNet.</strong> <code>11x11</code> first-layer filters with stride <code>4</code>, ReLU, local response normalization, overlapping pooling, dropout, data augmentation, and a split across two GPUs.</li>
              <li><strong>ZFNet.</strong> Uses deconvnet-style visualization to understand feature maps; improves AlexNet by reducing first-layer stride and filter size.</li>
              <li><strong>VGGNet.</strong> Depth increase via many stacked small convolutions, illustrated in the VGG-16 diagram.</li>
              <li><strong>GoogLeNet.</strong> Uses <code>1x1</code> reductions and inception modules to grow depth/width while keeping parameter count controlled; auxiliary classifiers support gradient flow during training.</li>
              <li><strong>ResNet.</strong> Adds shortcut connections to make very deep optimization easier without extra parameters.</li>
            </ul>
            <p><strong>Illustrative comparison from the lecture lab slide.</strong></p>
            <p>A logistic network improves to a ReLU MLP, which improves again to a simple convolutional network on MNIST. This is used to justify the architecture, not just to report scores.</p>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>Dense vs convolution.</strong> Dense layers have all-to-all, location-specific weights; convolution layers are sparse and share weights across space.</li>
              <li><strong>Convolution vs pooling.</strong> Convolution has trainable filters and mixes information across depth; pooling has no trainable parameters and acts independently on each feature map.</li>
              <li><strong>Average pooling vs max-pooling.</strong> Average pooling is historically common; max-pooling is presented as more common in practice and better for presence detection.</li>
              <li><strong>Flatten vs learned layer.</strong> Flatten only reshapes the tensor; it does not change values and introduces no parameters.</li>
              <li><strong>Architecture signatures.</strong> AlexNet -> two GPUs and ReLU-era scaling; ZFNet -> deconvnet-driven inspection; GoogLeNet -> <code>1x1</code> reduction and inception; ResNet -> shortcut connections.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>When justifying CNN over MLP for images, mention both spatial structure and parameter efficiency.</li>
              <li>For parameter-count comparisons, the lecture's ranking is conceptually clear: dense layers have the most parameters, convolution fewer because of sparsity and sharing, pooling none.</li>
              <li>For convolution versus pooling, specify that convolution filters span the full input depth while pooling acts on each feature map separately.</li>
              <li>For flatten, say "reshape only" and "no trainable parameters".</li>
              <li>For architecture-matching questions, connect each name to the design idea rather than trying to memorize disconnected trivia.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam asks exactly the kinds of questions this chapter prepares for: why CNNs fit image classification better than MLPs, dense-versus-conv-versus-pooling parameter comparisons, convolution-versus-pooling distinctions, flatten-layer role, and signature features of famous CNN families.</p>
            <p>One important fidelity note: the provided lecture PDFs clearly cover LeNet, AlexNet, ZFNet, VGGNet, GoogLeNet, and ResNet. They do <em>not</em> explicitly cover Xception, YOLO, or segmentation/object-detection pipelines in the available material, so this synthesis stays within what is actually present in the lectures.</p>
            """
        ),
        "sources": [
            {
                "lecture": "Deep Learning Lecture 3",
                "pdf": "2026_DL_3.pdf",
                "slides": "7-31",
                "topics": "Convolution operator, hyperparameters, zero-padding, sparse connectivity, pooling, canonical CNN pipeline.",
            },
            {
                "lecture": "Deep Learning Lecture 3",
                "pdf": "2026_DL_3.pdf",
                "slides": "33-47",
                "topics": "Data preprocessing, data augmentation, noise-based regularization, CNN backpropagation, MNIST example networks.",
            },
            {
                "lecture": "Deep Learning Lecture 3",
                "pdf": "2026_DL_3.pdf",
                "slides": "56-120",
                "topics": "Datasets and architecture gallery: LeNet, AlexNet, ZFNet, VGGNet, GoogLeNet, ResNet.",
            },
        ],
    },
    {
        "slug": "06-recurrent-neural-networks-and-embeddings",
        "label": "RNNs and Embeddings",
        "title": "Recurrent Neural Networks, Sequence Training, and Embeddings",
        "overview": compact(
            """
            <p>This chapter covers the sequence-modeling lecture: recurrent neural-network architectures, backpropagation through time, vanishing and exploding gradients in the recurrent setting, gating with LSTM and GRU, truncated BPTT, 1-D convolutions for sequences, autoencoders, and embeddings.</p>
            <p>It matters because the course treats recurrence as the natural extension of neural networks from static inputs to time-dependent or ordered inputs. The exam-aligned questions are about the recurrence equation, the specific meaning of vanishing gradient in RNNs, and the computational motivation for TBPTT.</p>
            <p>The lecture's key conceptual shift is parameter sharing over time rather than over space. Once the same recurrent weights are reused across many time steps, memory and gradient propagation become the central issues.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Hidden state.</strong> Internal recurrent memory vector carrying information from one time step to the next.</li>
              <li><strong>Unfolded RNN.</strong> Time-expanded view of a recurrent network where one recurrent cell becomes a long chain of tied copies.</li>
              <li><strong>Deep RNN.</strong> Recurrent network with multiple hidden layers stacked vertically.</li>
              <li><strong>Bi-directional RNN (BRNN).</strong> Sequence model using one recurrence forward in time and one backward in time.</li>
              <li><strong>BPTT.</strong> Backpropagation through time: gradient computation on the unfolded recurrent graph.</li>
              <li><strong>Vanishing / exploding gradient in RNNs.</strong> Product of many Jacobian factors shrinks or grows exponentially, making early-time influence too small or too unstable.</li>
              <li><strong>Gradient clipping.</strong> Cap large gradients to stabilize training.</li>
              <li><strong>LSTM.</strong> Gated recurrent architecture introducing a cell state and gates to mitigate structural vanishing/exploding along the memory path.</li>
              <li><strong>GRU.</strong> Simpler gated recurrent unit with reset and update gates and no separate cell state.</li>
              <li><strong>TBPTT.</strong> Truncated backpropagation through time, where the forward and backward horizons are limited.</li>
              <li><strong>Autoencoder.</strong> Network mapping data to itself through a latent representation, often with a lower-dimensional bottleneck.</li>
              <li><strong>One-hot encoding.</strong> Sparse discrete representation with one active coordinate per category.</li>
              <li><strong>Embedding.</strong> Learned dense continuous representation of a discrete category.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Recurrence means parameter sharing across time.</strong> The same recurrent matrices are reused at every time step, which is why the unfolded network can be deep even when the cell definition is simple.</li>
              <li><strong>The hidden state is the memory carrier.</strong> Each new state mixes the previous state and current input, so forgetting or preserving information becomes a structural issue.</li>
              <li><strong>Vanishing gradient in RNNs has a temporal interpretation.</strong> The lecture is careful here: the whole gradient does not literally become zero. Rather, the terms corresponding to early inputs become negligible, so long-term dependencies are not learned.</li>
              <li><strong>Gates create protected memory paths.</strong> LSTM and GRU keep part of the existing state and add new content on top of it, which creates shortcut-like paths for information and gradients.</li>
              <li><strong>TBPTT is a computational compromise.</strong> It lowers memory use and often speeds training, but it may worsen the long-term memory problem because the backward horizon is shortened.</li>
              <li><strong>Embeddings are trainable replacements for one-hot vectors.</strong> The lecture frames them as low-dimensional dense representations where geometric relations may become meaningful after training.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Base RNN equations.</strong></p>
            <div class="formula"><code>h<sub>t</sub> = tanh( W<sub>HH</sub> h<sub>t-1</sub> + W<sub>IH</sub> x<sub>t</sub> + b<sub>h</sub> )</code></div>
            <div class="formula"><code>y^<sub>t</sub> = softmax( W<sub>HO</sub> h<sub>t</sub> + b<sub>out</sub> )</code></div>
            <p>For a BRNN with fully connected output, the lecture writes:</p>
            <div class="formula"><code>y^<sub>t</sub> = W<sub>HO</sub><sup>-&gt;</sup> h<sub>t</sub><sup>-&gt;</sup> + W<sub>HO</sub><sup>&lt;-</sup> h<sub>t</sub><sup>&lt;-</sup> + b<sub>o</sub></code></div>
            <p><strong>BPTT core equation.</strong></p>
            <div class="formula"><code>&part;L<sub>K</sub> / &part;W<sub>HH</sub> = (&part;L<sub>K</sub> / &part;y^<sub>K</sub>) (&part;y^<sub>K</sub> / &part;h<sub>K</sub>) &sum;<sub>k=1</sub><sup>K</sup> ( &prod;<sub>m=k+1</sub><sup>K</sup> &part;h<sub>m</sub> / &part;h<sub>m-1</sub> ) (&part;h<sub>k</sub> / &part;W<sub>HH</sub>)</code></div>
            <div class="formula"><code>&part;h<sub>m</sub> / &part;h<sub>m-1</sub> = W<sub>HH</sub> tanh'( W<sub>HH</sub>h<sub>m-1</sub> + W<sub>IH</sub>x<sub>m</sub> + b<sub>h</sub> )</code></div>
            <p><strong>Vanishing gradient mechanism.</strong> Because <code>tanh'(u) &le; 1</code>, if the operator norm of the recurrent Jacobian stays below one, products of the form <code>&prod; &part;h<sub>m</sub>/&part;h<sub>m-1</sub></code> shrink, so early-time contributions become negligible.</p>
            <p><strong>Exploding gradient countermeasure.</strong></p>
            <p>The lecture recommends gradient clipping and also mentions penalizations designed to preserve gradient norms over time.</p>
            <p><strong>LSTM.</strong></p>
            <div class="formula"><code>c<sub>t</sub> = f<sub>t</sub> &odot; c<sub>t-1</sub> + i<sub>t</sub> &odot; g<sub>t</sub></code></div>
            <div class="formula"><code>&part;c<sub>t</sub> / &part;c<sub>t-1</sub> = diag(f<sub>t</sub>)</code></div>
            <div class="formula"><code>&part;L<sub>K</sub> / &part;c<sub>k</sub> = ( &prod;<sub>m=k+1</sub><sup>K</sup> diag(f<sub>m</sub>) ) (&part;L<sub>K</sub> / &part;c<sub>K</sub>)</code></div>
            <p>The lecture's message is that the additive cell-state path mitigates structural vanishing/exploding effects, even if it does not magically remove all optimization difficulty.</p>
            <p><strong>GRU.</strong></p>
            <div class="formula"><code>r<sub>t</sub> = &sigma;(W<sub>r,h</sub>h<sub>t-1</sub> + W<sub>r,x</sub>x<sub>t</sub> + b<sub>r</sub>)</code></div>
            <div class="formula"><code>z<sub>t</sub> = &sigma;(W<sub>z,h</sub>h<sub>t-1</sub> + W<sub>z,x</sub>x<sub>t</sub> + b<sub>z</sub>)</code></div>
            <div class="formula"><code>h~<sub>t</sub> = tanh( W<sub>h</sub>(r<sub>t</sub> &odot; h<sub>t-1</sub>) + W<sub>x</sub>x<sub>t</sub> + b )</code></div>
            <div class="formula"><code>h<sub>t</sub> = z<sub>t</sub> &odot; h<sub>t-1</sub> + (1 - z<sub>t</sub>) &odot; h~<sub>t</sub></code></div>
            <p><strong>TBPTT.</strong></p>
            <div class="formula"><code>TBPTT(k<sub>1</sub>, k<sub>2</sub>): run forward for k<sub>1</sub> steps, backpropagate for k<sub>2</sub> steps, update, repeat</code></div>
            <p>The lecture highlights several configurations, including <code>TBPTT(K, K)</code> as full BPTT and <code>TBPTT(k<sub>1</sub>, k<sub>1</sub>)</code> as a common practical choice.</p>
            <p><strong>Embeddings.</strong></p>
            <div class="formula"><code>embedding(x) = W one_hot(x), with W in R<sup>d x n</sup></code></div>
            <p>Embeddings are dense, continuous, and trainable. Their axes have no fixed meaning a priori, but the geometry can become semantically useful after training.</p>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>Deep feedforward vanishing gradient vs recurrent vanishing gradient.</strong> In RNNs, the lecture emphasizes loss of influence from early time steps rather than a blanket statement that "the gradient is zero".</li>
              <li><strong>Standard RNN vs LSTM/GRU.</strong> Standard RNN fully refreshes hidden content each step; LSTM and GRU keep part of the previous content through gates and shortcut-style memory paths.</li>
              <li><strong>BPTT vs TBPTT.</strong> Full BPTT is exact for the unfolded horizon but expensive; TBPTT is cheaper and lighter on memory but weaker on long dependencies.</li>
              <li><strong>One-hot vs embedding.</strong> One-hot is sparse and high-dimensional with interpretable axes; embeddings are dense and low-dimensional with learned geometry.</li>
              <li><strong>Autoencoder vs classifier.</strong> Autoencoders map data to itself for representation learning rather than directly predicting external labels.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>For the hidden-state equation, write the recurrence explicitly and distinguish the hidden-state size from the number of hidden layers.</li>
              <li>For vanishing gradient in RNNs, explain the role of repeated Jacobian products and the resulting loss of long-term dependency learning.</li>
              <li>For TBPTT, mention both advantages and drawback: cheaper computation and memory, but more difficulty with long-term temporal dependencies.</li>
              <li>For LSTM/GRU, focus on the idea of gated memory preservation rather than trying to reproduce every gate diagram detail from memory.</li>
              <li>For embeddings, explain why one-hot vectors become impractical for large vocabularies and why dense trainable vectors help.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam directly asks for the standard RNN hidden-state equation, the RNN-specific interpretation of vanishing gradients, and the definition plus tradeoff of truncated backpropagation through time.</p>
            <p>The most important exam habit here is precision of wording: for RNNs, saying only "the gradient becomes small" is weaker than saying "terms linked to early time steps become negligible, so the network forgets long-range dependencies".</p>
            """
        ),
        "sources": [
            {
                "lecture": "Deep Learning Lecture 4",
                "pdf": "2026_DL_4.pdf",
                "slides": "12-20",
                "topics": "Base RNN, unfolded view, deep RNN, bi-directional RNN, recurrence equations.",
            },
            {
                "lecture": "Deep Learning Lecture 4",
                "pdf": "2026_DL_4.pdf",
                "slides": "21-45",
                "topics": "BPTT equation, vanishing/exploding gradients, clipping, LSTM, GRU, comparison of gated models.",
            },
            {
                "lecture": "Deep Learning Lecture 4",
                "pdf": "2026_DL_4.pdf",
                "slides": "50-55",
                "topics": "BPTT alternatives and truncated BPTT configurations.",
            },
            {
                "lecture": "Deep Learning Lecture 4",
                "pdf": "2026_DL_4.pdf",
                "slides": "57-73",
                "topics": "1-D convolutions, WaveNet, autoencoders, one-hot encoding, embeddings, neural-network pipeline advice.",
            },
        ],
    },
    {
        "slug": "07-optimization-extensions-ii-and-dl-optimizers",
        "label": "Optimization Extensions II",
        "title": "Optimization Extensions II and Deep-Learning Optimizers",
        "overview": compact(
            """
            <p>This final optimization chapter finishes the taxonomy with coordinate methods, adaptive step-size ideas, and the optimizer recipes used in deep-learning libraries. It also includes the wrap-up perspective on why modern deep-learning optimizers combine several ingredients at once.</p>
            <p>It matters because the course stops treating optimizers as purely theoretical objects and starts comparing them as practical engineering compromises: stochasticity, coordinate dependence, momentum, adaptivity, and acceptable low precision.</p>
            <p>The key message is that optimizer design is compositional. Adagrad, RMSprop, and Adam are not magical black boxes: they are stochastic gradient methods equipped with coordinate-dependent adaptive scaling, and sometimes momentum.</p>
            """
        ),
        "definitions": compact(
            """
            <ul>
              <li><strong>Coordinate method.</strong> Optimization method updating only one coordinate or one coordinate-wise scaled component at a time.</li>
              <li><strong>Coordinate-dependent step size (CDSS).</strong> Use a separate step size for each coordinate.</li>
              <li><strong>Coordinate gradient descent (CGD).</strong> Randomly sample one coordinate and update only that coordinate according to the partial derivative.</li>
              <li><strong>Exact coordinate descent (ECD).</strong> Update one coordinate by minimizing exactly along that coordinate direction.</li>
              <li><strong>Polyak step size.</strong> Adaptive step size based on the current objective gap and gradient norm.</li>
              <li><strong>Barzilai-Borwein step size.</strong> Adaptive step size based on the last displacement and the last gradient difference.</li>
              <li><strong>Adagrad.</strong> Coordinate-dependent stochastic method with cumulative squared gradients in the denominator.</li>
              <li><strong>RMSprop.</strong> Adagrad-style method replacing cumulative sums by an exponential moving average.</li>
              <li><strong>Adam.</strong> RMSprop-like second-moment adaptation plus an exponential moving average of the gradients themselves, i.e. momentum.</li>
            </ul>
            """
        ),
        "key_concepts": compact(
            """
            <ul>
              <li><strong>Coordinate methods lower the cost of one iteration.</strong> The lecture compares them to GD by emphasizing that a coordinate update can be roughly <code>d</code> times cheaper while still following a meaningful descent direction.</li>
              <li><strong>Adaptivity estimates local curvature without Hessians.</strong> Polyak and Barzilai-Borwein are both motivated by wanting larger, less pessimistic step sizes than the universal <code>1/L</code>.</li>
              <li><strong>Deep-learning optimizers aim at low-to-medium precision efficiently.</strong> The lecture's summary slide explicitly classifies Adagrad, RMSprop, and Adam as stochastic, coordinate-dependent, adaptive, and suited to low precision.</li>
              <li><strong>Optimizer recipes combine ingredients.</strong> In practice one often wants stochastic gradients for scale, momentum for directional persistence, and coordinate-wise adaptation because gradient magnitudes can differ a lot across layers and parameters.</li>
              <li><strong>Loss landscapes in deep learning justify pragmatism.</strong> The lecture ties optimizer choice to nonconvexity, scale, and the fact that training rarely requires extremely high deterministic precision.</li>
            </ul>
            """
        ),
        "math": compact(
            """
            <p><strong>Coordinate methods.</strong></p>
            <div class="formula"><code>CDSS: &theta;<sub>t+1</sub> = &theta;<sub>t</sub> - &eta; &odot; d &nabla;f(&theta;<sub>t</sub>)</code></div>
            <div class="formula"><code>CGD: update only coordinate j<sub>t</sub>, ( &theta;<sub>t+1</sub> )<sub>j</sub> = ( &theta;<sub>t</sub> )<sub>j</sub> - &eta;<sub>j</sub>( &nabla;f(&theta;<sub>t</sub>) )<sub>j</sub></code></div>
            <p>The lecture motivates coordinate methods through diagonal quadratic structure: if curvature is essentially coordinate-wise, scaling coordinates separately makes immediate sense.</p>
            <div class="formula"><code>CGD theorem slide: E[f(&theta;<sub>t+1</sub>) - f(&theta;*)] &le; d/(1+t) ( f(&theta;<sub>0</sub>) - f(&theta;*) + (1/2)||&theta;<sub>0</sub> - &theta;*||<sup>2</sup><sub>L</sub> )</code></div>
            <p><strong>Polyak step size.</strong></p>
            <div class="formula"><code>&eta;<sub>t</sub><sup>PS</sup> = 2( f(&theta;<sub>t</sub>) - f(&theta;*) ) / ||&nabla;f(&theta;<sub>t</sub>)||<sup>2</sup></code></div>
            <p>The lecture emphasizes that this step size is larger than the pessimistic <code>1/L</code> but requires knowledge of the optimal function value <code>f*</code>.</p>
            <p><strong>Barzilai-Borwein step size.</strong></p>
            <div class="formula"><code>&eta;<sub>t</sub><sup>BB</sup> = &lt;&theta;<sub>t</sub> - &theta;<sub>t-1</sub>, &nabla;f(&theta;<sub>t</sub>) - &nabla;f(&theta;<sub>t-1</sub>)&gt; / ||&nabla;f(&theta;<sub>t</sub>) - &nabla;f(&theta;<sub>t-1</sub>)||<sup>2</sup></code></div>
            <p><strong>Generic deep-learning optimizer template.</strong></p>
            <div class="formula"><code>&theta;<sub>t</sub> = &theta;<sub>t-1</sub> - &eta;<sub>t</sub> d g<sub>t</sub>(&theta;<sub>t-1</sub>) + &beta;<sub>t</sub>(&theta;<sub>t-1</sub> - &theta;<sub>t-2</sub>)</code></div>
            <p>This single template is used in the lecture to explain Adagrad, RMSprop, and Adam as combinations of stochastic gradients, coordinate dependence, adaptation, and sometimes momentum.</p>
            <p><strong>Adagrad.</strong></p>
            <div class="formula"><code>&eta;<sub>t</sub> = &gamma;<sub>0</sub> / sqrt( &sum;<sub>&tau;=1</sub><sup>t</sup> (g<sub>&tau;</sub>(&theta;<sub>&tau;-1</sub>))<sup>2</sup> + &epsilon; )</code></div>
            <p>The division is coordinate-wise. Large accumulated gradients shrink future learning rates on those coordinates.</p>
            <p><strong>RMSprop.</strong></p>
            <div class="formula"><code>v<sub>t</sub> = &alpha;v<sub>t-1</sub> + (1 - &alpha;)(g<sub>t</sub>(&theta;<sub>t-1</sub>))<sup>2</sup></code></div>
            <div class="formula"><code>&eta;<sub>t</sub><sup>RMSprop</sup> = &gamma;<sub>0</sub> / sqrt(v<sub>t</sub> + &epsilon;)</code></div>
            <p><strong>Adam.</strong></p>
            <div class="formula"><code>m<sub>t</sub> = (1 - &beta;<sub>1</sub>) g<sub>t</sub>(&theta;<sub>t-1</sub>) + &beta;<sub>1</sub> m<sub>t-1</sub></code></div>
            <div class="formula"><code>v<sub>t</sub> = &alpha;v<sub>t-1</sub> + (1 - &alpha;)(g<sub>t</sub>(&theta;<sub>t-1</sub>))<sup>2</sup></code></div>
            <div class="formula"><code>&theta;<sub>t</sub> = &theta;<sub>t-1</sub> - (&gamma;<sub>0</sub> / sqrt(v~<sub>t</sub> + &epsilon;)) m~<sub>t</sub></code></div>
            <div class="formula"><code>m~<sub>t</sub> = m<sub>t</sub> / (1 - &beta;<sub>1</sub><sup>t</sup>), &nbsp; v~<sub>t</sub> = v<sub>t</sub> / (1 - &alpha;<sup>t</sup>)</code></div>
            <p>The lecture presents Adam as RMSprop plus a momentum-like first-moment estimate and bias correction.</p>
            """
        ),
        "distinctions": compact(
            """
            <ul>
              <li><strong>Coordinate descent vs full-gradient descent.</strong> Coordinate methods reduce iteration cost and can fit anisotropic structure, but they do not use all gradient information at once.</li>
              <li><strong>Polyak vs Barzilai-Borwein.</strong> Both are adaptive and larger than a worst-case <code>1/L</code> rule, but Polyak needs the optimal value <code>f*</code>, while BB only uses the last two iterates and gradients.</li>
              <li><strong>Adagrad vs RMSprop.</strong> Adagrad accumulates all past squared gradients and can become too conservative; RMSprop uses a moving window through an exponential average.</li>
              <li><strong>RMSprop vs Adam.</strong> Adam adds a momentum-style first-moment average on top of RMSprop's second-moment normalization.</li>
              <li><strong>Theoretical optimizer taxonomy vs library names.</strong> The lecture keeps reminding that these named optimizers are combinations of more primitive design choices.</li>
            </ul>
            """
        ),
        "exam_understanding": compact(
            """
            <ul>
              <li>For adaptive methods, explain the motivation: larger local step sizes than the globally pessimistic <code>1/L</code>, not just "better in practice".</li>
              <li>For Adam-like methods, describe the ingredients explicitly: stochastic gradients, coordinate-wise scaling, adaptivity, and momentum.</li>
              <li>For large-scale nonconvex deep-learning problems, the lecture's practical ranking logic favors adaptive stochastic methods because they cope with scale and only low precision is typically required.</li>
              <li>When asked to rank methods or justify fit, mention both the advantage and the drawback. Memory cost, curvature handling, dependence on <code>n</code> and <code>d</code>, and target precision all matter.</li>
            </ul>
            """
        ),
        "exam_alignment": compact(
            """
            <p>The sample exam asks about method choice under poor conditioning, large-scale finite sums, variance reduction, and ranking of optimizers for a large nonconvex deep-learning problem. This chapter provides the vocabulary needed to justify such rankings instead of guessing them.</p>
            <p>A good answer does not stop at naming a method. It says why that method matches the regime: large <code>n</code>, large <code>d</code>, poor conditioning, moderate precision, or nonconvex deep-network training.</p>
            """
        ),
        "sources": [
            {
                "lecture": "Optimization Lecture 3",
                "pdf": "APM52445-Optimization-Lect3.pdf",
                "slides": "47-54",
                "topics": "Coordinate methods, coordinate-wise descent variants, theory and cost comparison.",
            },
            {
                "lecture": "Optimization Lecture 3",
                "pdf": "APM52445-Optimization-Lect3.pdf",
                "slides": "58-63",
                "topics": "Adaptive step sizes, Polyak and Barzilai-Borwein heuristics.",
            },
            {
                "lecture": "Optimization Lecture 3",
                "pdf": "APM52445-Optimization-Lect3.pdf",
                "slides": "67-77",
                "topics": "Loss landscape in deep learning, optimizer recipes in libraries, Adagrad, RMSprop, Adam, summary of deep-learning methods.",
            },
        ],
    },
]


SUPPORT_PAGES = [
    {"slug": "exam-recap", "label": "Exam Recap"},
    {"slug": "quiz-trainer", "label": "Quiz Trainer"},
]

CHAPTER_LOOKUP = {str(chapter["slug"]): chapter for chapter in CHAPTERS}
QUIZ_BANK = [
    {
        **question,
        "chapter_label": str(CHAPTER_LOOKUP[str(question["chapter"])]["label"]),
        "chapter_title": str(CHAPTER_LOOKUP[str(question["chapter"])]["title"]),
        "prompt_html": render_rich_text(str(question["prompt"])),
        "model_answer_html": render_rich_text(str(question["model_answer"])),
        "choices_html": [render_rich_text(str(choice)) for choice in question.get("choices", [])],
        "key_points_html": [render_rich_text(str(point)) for point in question.get("key_points", [])],
    }
    for question in build_quiz_bank()
]

SCOPE_FLAG_META = {
    "lecture-backed": ("Lecture-backed", "lecture-backed"),
    "mixed": ("Mixed Scope", "mixed"),
    "correction-only": ("Correction-only", "correction-only"),
    "terse-correction": ("Correction Terse", "terse-correction"),
}


SOURCE_MAP = {
    "course": "MAP545 - Deep Learning and Optimization",
    "content_sources": [
        "APM52445_Optimization_2026_Lect1_annot.pdf",
        "APM52445-Optimization-Lect2.pdf",
        "APM52445-Optimization-Lect3.pdf",
        "2026_DL_1.pdf",
        "2026_DL_2.pdf",
        "2026_DL_3.pdf",
        "2026_DL_4.pdf",
    ],
    "exam_question_source": "Exam_Map545.pdf",
    "exam_guide_only": "Final Optimization.pdf",
    "chapters": [
        {
            "slug": chapter["slug"],
            "title": chapter["title"],
            "sources": chapter["sources"],
        }
        for chapter in CHAPTERS
    ],
    "support_pages": SUPPORT_PAGES,
}


def extract_pdf_text(pdf_name: str) -> dict[str, object]:
    fitz.TOOLS.mupdf_display_errors(False)
    doc = fitz.open(PDF_ROOT / pdf_name)
    page_records: list[dict[str, object]] = []
    for index, page in enumerate(doc, start=1):
        raw_text = page.get_text("text").strip()
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        slide_label = None
        for candidate in reversed(lines[-4:]):
            if re.fullmatch(r"\d+\s*/\s*\d+", candidate) or re.fullmatch(r"\d+", candidate):
                slide_label = candidate.replace(" ", "")
                break
        page_records.append(
            {
                "pdf_page": index,
                "slide_label": slide_label,
                "title": lines[0] if lines else f"Page {index}",
                "text": raw_text,
            }
        )
    return {
        "pdf": pdf_name,
        "page_count": len(page_records),
        "pages": page_records,
    }


def extract_pdf_cache() -> dict[str, object]:
    return {
        "course": SOURCE_MAP["course"],
        "lecture_pdfs": [extract_pdf_text(name) for name in SOURCE_MAP["content_sources"]],
        "exam_question_pdf": extract_pdf_text(SOURCE_MAP["exam_question_source"]),
        "exam_guide_pdf": extract_pdf_text(SOURCE_MAP["exam_guide_only"]),
        "note": (
            "This cache stores local text extracted from the PDFs in this folder. "
            "Lecture PDFs remain the course-content source for chapter pages; the local exam PDFs are used for the exam recap and quiz emphasis."
        ),
    }


CSS = compact(
    """
    :root {
      --paper: #fbf7ee;
      --paper-strong: #f1e8d6;
      --ink: #22201b;
      --muted: #6a6458;
      --border: #d7c9ae;
      --accent: #9b5c2d;
      --accent-dark: #5f3318;
      --card: #fffdf8;
      --shadow: 0 16px 40px rgba(73, 46, 24, 0.08);
      --max-width: 1100px;
    }

    * { box-sizing: border-box; }

    html {
      scroll-behavior: smooth;
    }

    body {
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(155, 92, 45, 0.11), transparent 28%),
        radial-gradient(circle at top right, rgba(95, 51, 24, 0.10), transparent 24%),
        linear-gradient(180deg, #f5efe2 0%, #fbf7ee 16%, #f9f2e3 100%);
      font-family: "Iowan Old Style", "Palatino Linotype", "Book Antiqua", Georgia, serif;
      line-height: 1.6;
    }

    a {
      color: var(--accent-dark);
    }

    a:hover {
      color: var(--accent);
    }

    code {
      font-family: "SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace;
      font-size: 0.95em;
      background: rgba(95, 51, 24, 0.06);
      padding: 0.12rem 0.34rem;
      border-radius: 0.3rem;
    }

    .page {
      width: min(var(--max-width), calc(100vw - 2rem));
      margin: 0 auto;
      padding: 1.25rem 0 4rem;
    }

    .hero {
      margin-top: 1rem;
      background: linear-gradient(135deg, rgba(155, 92, 45, 0.14), rgba(255, 255, 255, 0.78));
      border: 1px solid rgba(95, 51, 24, 0.12);
      border-radius: 1.5rem;
      padding: 1.6rem 1.6rem 1.3rem;
      box-shadow: var(--shadow);
    }

    .eyebrow {
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent-dark);
      font-size: 0.82rem;
      margin: 0 0 0.3rem;
    }

    h1 {
      margin: 0;
      line-height: 1.12;
      font-size: clamp(2rem, 4vw, 3.3rem);
    }

    .subtitle {
      color: var(--muted);
      max-width: 70ch;
      margin-top: 0.9rem;
      font-size: 1.02rem;
    }

    .top-nav,
    .chapter-nav {
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-top: 1rem;
    }

    .nav-pill {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      text-decoration: none;
      border-radius: 999px;
      padding: 0.55rem 0.9rem;
      background: rgba(255, 255, 255, 0.76);
      border: 1px solid rgba(95, 51, 24, 0.12);
      color: var(--accent-dark);
      font-size: 0.95rem;
    }

    .nav-pill.active {
      background: rgba(155, 92, 45, 0.18);
      font-weight: 700;
    }

    .grid {
      display: grid;
      gap: 1rem;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      margin-top: 1.2rem;
    }

    .card,
    .panel {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 1.25rem;
      box-shadow: var(--shadow);
      padding: 1.2rem 1.2rem 1rem;
    }

    .card h3,
    .panel h2 {
      margin-top: 0;
      line-height: 1.18;
    }

    .card p,
    .panel p,
    .panel li {
      max-width: 74ch;
    }

    .sections {
      display: grid;
      gap: 1rem;
      margin-top: 1rem;
    }

    .formula {
      margin: 0.8rem 0;
      padding: 0.8rem 0.95rem;
      border-left: 4px solid var(--accent);
      background: linear-gradient(90deg, rgba(155, 92, 45, 0.09), rgba(255, 255, 255, 0.96));
      border-radius: 0.8rem;
      overflow-x: auto;
    }

    .formula mjx-container {
      margin: 0 !important;
      font-size: 1.1rem !important;
    }

    .source-note {
      margin-top: 0.9rem;
      padding: 0.8rem 0.95rem;
      background: rgba(241, 232, 214, 0.75);
      border-radius: 0.9rem;
      border: 1px solid var(--border);
      color: var(--accent-dark);
      font-size: 0.95rem;
    }

    .source-list,
    .toc,
    .must-know-list {
      padding-left: 1.2rem;
    }

    .chapter-links {
      display: grid;
      gap: 1rem;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      margin-top: 1.1rem;
    }

    .chapter-link {
      text-decoration: none;
      color: inherit;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 1.2rem;
      padding: 1rem;
      box-shadow: var(--shadow);
      transition: transform 0.16s ease, border-color 0.16s ease;
    }

    .chapter-link:hover {
      transform: translateY(-2px);
      border-color: var(--accent);
    }

    .chapter-number {
      color: var(--accent-dark);
      font-size: 0.84rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }

    .tool-links,
    .recap-toc {
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-top: 1rem;
    }

    .tool-link {
      text-decoration: none;
      color: inherit;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 1.2rem;
      padding: 1rem;
      box-shadow: var(--shadow);
      min-width: min(100%, 290px);
      flex: 1 1 290px;
    }

    .recap-entry {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 1.2rem;
      box-shadow: var(--shadow);
      padding: 1.1rem 1.15rem 1rem;
    }

    .entry-head,
    .question-top {
      display: flex;
      justify-content: space-between;
      gap: 0.75rem;
      align-items: flex-start;
      flex-wrap: wrap;
    }

    .question-number {
      color: var(--accent-dark);
      font-size: 0.84rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      margin: 0 0 0.35rem;
    }

    .badge-row,
    .question-tags,
    .chapter-ref-links {
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-top: 0.6rem;
    }

    .badge,
    .tag,
    .status-chip {
      display: inline-flex;
      align-items: center;
      border-radius: 999px;
      padding: 0.18rem 0.6rem;
      font-size: 0.83rem;
      border: 1px solid rgba(95, 51, 24, 0.15);
      background: rgba(95, 51, 24, 0.07);
      color: var(--accent-dark);
    }

    .badge.lecture-backed {
      background: rgba(86, 124, 73, 0.14);
      color: #355127;
      border-color: rgba(53, 81, 39, 0.18);
    }

    .badge.mixed {
      background: rgba(155, 92, 45, 0.12);
    }

    .badge.correction-only,
    .badge.terse-correction {
      background: rgba(168, 62, 35, 0.12);
      color: #7a2712;
      border-color: rgba(122, 39, 18, 0.2);
    }

    .warning-box,
    .reveal-box {
      margin-top: 0.9rem;
      padding: 0.85rem 0.95rem;
      border-radius: 0.95rem;
      border: 1px solid var(--border);
      background: rgba(241, 232, 214, 0.58);
    }

    .warning-box {
      border-color: rgba(122, 39, 18, 0.22);
      background: rgba(168, 62, 35, 0.08);
    }

    .meta-list,
    .answer-checklist,
    .chapter-ref-list {
      padding-left: 1.2rem;
      margin: 0.65rem 0 0;
    }

    .comparison-table {
      width: 100%;
      border-collapse: collapse;
      margin-top: 0.9rem;
      font-size: 0.95rem;
      background: rgba(255, 255, 255, 0.75);
      border-radius: 0.85rem;
      overflow: hidden;
    }

    .comparison-table th,
    .comparison-table td {
      text-align: left;
      padding: 0.7rem 0.75rem;
      border-bottom: 1px solid rgba(95, 51, 24, 0.1);
      vertical-align: top;
    }

    .comparison-table th {
      background: rgba(155, 92, 45, 0.08);
      color: var(--accent-dark);
      font-weight: 700;
    }

    .quiz-toolbar {
      display: grid;
      gap: 1rem;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      margin-top: 1rem;
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 0.35rem;
    }

    .field label {
      font-weight: 700;
      color: var(--accent-dark);
      font-size: 0.92rem;
    }

    .field select,
    .field input,
    .text-answer,
    .fill-answer {
      width: 100%;
      border: 1px solid rgba(95, 51, 24, 0.18);
      border-radius: 0.9rem;
      background: rgba(255, 255, 255, 0.88);
      color: var(--ink);
      font: inherit;
      padding: 0.65rem 0.8rem;
    }

    .text-answer {
      min-height: 8rem;
      resize: vertical;
    }

    .quiz-actions,
    .question-actions,
    .mark-group {
      display: flex;
      gap: 0.6rem;
      flex-wrap: wrap;
      margin-top: 0.85rem;
    }

    .button {
      cursor: pointer;
      border: 1px solid rgba(95, 51, 24, 0.15);
      border-radius: 999px;
      padding: 0.56rem 0.9rem;
      background: rgba(255, 255, 255, 0.9);
      color: var(--accent-dark);
      font: inherit;
    }

    .button.primary {
      background: rgba(155, 92, 45, 0.14);
      font-weight: 700;
    }

    .stats-grid {
      display: grid;
      gap: 0.8rem;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      margin-top: 1rem;
    }

    .stat-card {
      background: rgba(255, 255, 255, 0.78);
      border: 1px solid rgba(95, 51, 24, 0.12);
      border-radius: 1rem;
      padding: 0.85rem 0.95rem;
    }

    .stat-card strong {
      display: block;
      font-size: 1.25rem;
      line-height: 1.1;
      color: var(--accent-dark);
    }

    .question-list {
      display: grid;
      gap: 1rem;
      margin-top: 1rem;
    }

    .quiz-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 1.2rem;
      box-shadow: var(--shadow);
      padding: 1.05rem 1.1rem 1rem;
    }

    .quiz-card.correct {
      border-color: rgba(53, 81, 39, 0.35);
    }

    .quiz-card.partial {
      border-color: rgba(155, 92, 45, 0.35);
    }

    .quiz-card.missed {
      border-color: rgba(122, 39, 18, 0.3);
    }

    .question-meta {
      color: var(--muted);
      font-size: 0.92rem;
      margin-top: 0.35rem;
    }

    .choice-list {
      display: grid;
      gap: 0.65rem;
      margin-top: 0.8rem;
    }

    .choice-row {
      display: flex;
      gap: 0.6rem;
      align-items: flex-start;
      padding: 0.65rem 0.7rem;
      border-radius: 0.9rem;
      background: rgba(255, 255, 255, 0.78);
      border: 1px solid rgba(95, 51, 24, 0.08);
    }

    .status-line {
      margin-top: 0.75rem;
      color: var(--accent-dark);
      font-size: 0.92rem;
      font-weight: 700;
    }

    .small-note {
      color: var(--muted);
      font-size: 0.92rem;
    }

    footer {
      color: var(--muted);
      font-size: 0.92rem;
      margin-top: 1.2rem;
      padding-top: 0.3rem;
    }

    @media (max-width: 720px) {
      .page {
        width: min(var(--max-width), calc(100vw - 1rem));
      }

      .hero,
      .panel,
      .card,
      .chapter-link {
        border-radius: 1rem;
      }
    }
    """
)


QUIZ_SCRIPT = compact(
    """
    (function () {
      const dataNode = document.getElementById("quiz-bank-data");
      if (!dataNode) {
        return;
      }

      const bank = JSON.parse(dataNode.textContent);
      const STORAGE_KEY = "map545-quiz-trainer-state-v1";

      const els = {
        chapter: document.getElementById("filter-chapter"),
        topic: document.getElementById("filter-topic"),
        difficulty: document.getElementById("filter-difficulty"),
        type: document.getElementById("filter-type"),
        size: document.getElementById("session-size"),
        summary: document.getElementById("quiz-summary"),
        list: document.getElementById("quiz-list"),
        newSession: document.getElementById("new-session"),
        reset: document.getElementById("reset-progress"),
      };

      const defaultState = {
        filters: {
          chapter: "",
          topic: "",
          difficulty: "",
          type: "",
        },
        sessionSize: "20",
        sessionIds: [],
        answers: {},
        revealed: {},
        selfMarks: {},
        objectiveResults: {},
      };

      function deepCopy(value) {
        return JSON.parse(JSON.stringify(value));
      }

      let state = loadState();

      function loadState() {
        try {
          const raw = localStorage.getItem(STORAGE_KEY);
          if (!raw) {
            return deepCopy(defaultState);
          }
          return Object.assign(deepCopy(defaultState), JSON.parse(raw));
        } catch (error) {
          return deepCopy(defaultState);
        }
      }

      function persist() {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      }

      function escapeHtml(value) {
        return String(value)
          .replaceAll("&", "&amp;")
          .replaceAll("<", "&lt;")
          .replaceAll(">", "&gt;")
          .replaceAll('"', "&quot;")
          .replaceAll("'", "&#39;");
      }

      function normalize(value) {
        return String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
      }

      function shuffle(items) {
        const copy = items.slice();
        for (let idx = copy.length - 1; idx > 0; idx -= 1) {
          const swapIdx = Math.floor(Math.random() * (idx + 1));
          const temp = copy[idx];
          copy[idx] = copy[swapIdx];
          copy[swapIdx] = temp;
        }
        return copy;
      }

      function uniqueSorted(values) {
        return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b));
      }

      function populateSelect(node, values, current, label) {
        node.innerHTML = "";
        const defaultOption = document.createElement("option");
        defaultOption.value = "";
        defaultOption.textContent = label;
        node.appendChild(defaultOption);
        values.forEach((value) => {
          const option = document.createElement("option");
          option.value = value;
          option.textContent = value;
          option.selected = value === current;
          node.appendChild(option);
        });
      }

      function filteredBank() {
        return bank.filter((question) => {
          return (
            (!state.filters.chapter || question.chapter_label === state.filters.chapter) &&
            (!state.filters.topic || question.topic === state.filters.topic) &&
            (!state.filters.difficulty || question.difficulty === state.filters.difficulty) &&
            (!state.filters.type || question.type === state.filters.type)
          );
        });
      }

      function desiredCount(pool) {
        if (state.sessionSize === "All") {
          return pool.length;
        }
        return Math.min(Number(state.sessionSize || "20"), pool.length);
      }

      function regenerateSession(pool) {
        const chosen = state.sessionSize === "All" ? pool : shuffle(pool).slice(0, desiredCount(pool));
        state.sessionIds = chosen.map((item) => item.id);
        persist();
        render();
      }

      function ensureSession(forceNew) {
        const pool = filteredBank();
        const validIds = new Set(pool.map((item) => item.id));
        state.sessionIds = state.sessionIds.filter((id) => validIds.has(id));

        if (forceNew || !state.sessionIds.length || state.sessionIds.length !== desiredCount(pool)) {
          regenerateSession(pool);
          return;
        }
        render();
      }

      function getSessionQuestions() {
        const byId = new Map(bank.map((item) => [item.id, item]));
        return state.sessionIds.map((id) => byId.get(id)).filter(Boolean);
      }

      function markClass(questionId) {
        return state.selfMarks[questionId] || state.objectiveResults[questionId] || "";
      }

      function renderSummary(session) {
        const total = session.length;
        const answered = session.filter((question) => {
          const value = state.answers[question.id];
          return typeof value === "string" ? value.trim() : value !== undefined;
        }).length;
        const correct = session.filter((question) => markClass(question.id) === "correct").length;
        const partial = session.filter((question) => markClass(question.id) === "partial").length;
        const missed = session.filter((question) => markClass(question.id) === "missed").length;

        els.summary.innerHTML = `
          <div class="stat-card"><strong>${total}</strong>Questions in current session</div>
          <div class="stat-card"><strong>${answered}</strong>Questions with an answer entered</div>
          <div class="stat-card"><strong>${correct}</strong>Marked or graded correct</div>
          <div class="stat-card"><strong>${partial}</strong>Marked partial</div>
          <div class="stat-card"><strong>${missed}</strong>Marked or graded missed</div>
        `;
      }

      function renderReveal(question) {
        const keyPoints = (question.key_points_html || [])
          .map((point) => `<li>${point}</li>`)
          .join("");
        const refs = (question.lecture_refs || [])
          .map((ref) => `<li>${escapeHtml(ref)}</li>`)
          .join("");
        return `
          <div class="reveal-box">
            <p><strong>Model answer.</strong> ${question.model_answer_html || escapeHtml(question.model_answer || "")}</p>
            <p><strong>Key points to mention.</strong></p>
            <ul class="answer-checklist">${keyPoints}</ul>
            <p><strong>Lecture references.</strong></p>
            <ul class="answer-checklist">${refs}</ul>
            <p class="small-note"><strong>Exam alignment.</strong> ${escapeHtml(question.exam_alignment || "")}</p>
          </div>
        `;
      }

      function renderQuestion(question, index) {
        const card = document.createElement("article");
        const status = markClass(question.id);
        card.className = `quiz-card ${status}`.trim();
        const metaTags = [
          question.chapter_label,
          question.topic,
          question.difficulty,
          question.type,
        ]
          .map((value) => `<span class="tag">${escapeHtml(value)}</span>`)
          .join("");

        let controlsHtml = "";
        if (question.type === "open") {
          controlsHtml = `
            <textarea class="text-answer" data-id="${question.id}" data-kind="open" placeholder="Write your answer here...">${escapeHtml(state.answers[question.id] || "")}</textarea>
            <div class="mark-group">
              <button class="button" data-action="mark" data-id="${question.id}" data-mark="correct">Mark Correct</button>
              <button class="button" data-action="mark" data-id="${question.id}" data-mark="partial">Mark Partial</button>
              <button class="button" data-action="mark" data-id="${question.id}" data-mark="missed">Mark Missed</button>
            </div>
          `;
        } else if (question.type === "fill") {
          controlsHtml = `
            <input class="fill-answer" data-id="${question.id}" data-kind="fill" value="${escapeHtml(state.answers[question.id] || "")}" placeholder="Type the missing formula or term">
            <div class="question-actions">
              <button class="button" data-action="check-fill" data-id="${question.id}">Check answer</button>
            </div>
          `;
        } else {
          const selected = String(state.answers[question.id] ?? "");
          controlsHtml = `
            <div class="choice-list">
              ${(question.choices_html || question.choices || [])
                .map(
                  (choice, choiceIndex) => `
                    <label class="choice-row">
                      <input type="radio" name="${question.id}" value="${choiceIndex}" data-id="${question.id}" data-kind="choice" ${selected === String(choiceIndex) ? "checked" : ""}>
                      <span>${choice}</span>
                    </label>
                  `
                )
                .join("")}
            </div>
          `;
        }

        const statusText = status
          ? `<div class="status-line">Status: ${escapeHtml(status)}</div>`
          : "";

        card.innerHTML = `
          <div class="question-top">
            <div>
              <p class="question-number">Question ${index + 1}</p>
              <h3>${question.prompt_html || escapeHtml(question.prompt)}</h3>
              <p class="question-meta">${escapeHtml(question.chapter_title)}. ${escapeHtml(question.topic)}.</p>
            </div>
          </div>
          <div class="question-tags">${metaTags}</div>
          ${controlsHtml}
          <div class="question-actions">
            <button class="button primary" data-action="toggle-reveal" data-id="${question.id}">
              ${state.revealed[question.id] ? "Hide answer" : "Show answer"}
            </button>
          </div>
          ${statusText}
          ${state.revealed[question.id] ? renderReveal(question) : ""}
        `;
        return card;
      }

      function render() {
        const session = getSessionQuestions();
        renderSummary(session);
        els.list.innerHTML = "";
        if (!session.length) {
          els.list.innerHTML = '<div class="panel"><p>No questions match the current filters. Relax one or more filters, or switch the session size.</p></div>';
          return;
        }
        session.forEach((question, index) => {
          els.list.appendChild(renderQuestion(question, index));
        });
        if (window.MathJax && window.MathJax.typesetPromise) {
          window.MathJax.typesetPromise([els.list]).catch(() => {});
        }
      }

      function setSelfMark(questionId, mark) {
        state.selfMarks[questionId] = mark;
        persist();
        render();
      }

      function evaluateChoice(questionId, value) {
        const question = bank.find((item) => item.id === questionId);
        if (!question) {
          return;
        }
        state.answers[questionId] = String(value);
        state.objectiveResults[questionId] =
          Number(value) === Number(question.correct_index) ? "correct" : "missed";
        persist();
        render();
      }

      function evaluateFill(questionId) {
        const question = bank.find((item) => item.id === questionId);
        if (!question) {
          return;
        }
        const value = normalize(state.answers[questionId] || "");
        const accepted = (question.accepted_answers || []).some((answer) => normalize(answer) === value);
        state.objectiveResults[questionId] = accepted ? "correct" : "missed";
        persist();
        render();
      }

      function wireEvents() {
        populateSelect(els.chapter, uniqueSorted(bank.map((item) => item.chapter_label)), state.filters.chapter, "All chapters");
        populateSelect(els.topic, uniqueSorted(bank.map((item) => item.topic)), state.filters.topic, "All topics");
        populateSelect(els.difficulty, uniqueSorted(bank.map((item) => item.difficulty)), state.filters.difficulty, "All difficulties");
        populateSelect(els.type, uniqueSorted(bank.map((item) => item.type)), state.filters.type, "All question types");
        els.size.value = state.sessionSize;

        els.chapter.addEventListener("change", (event) => {
          state.filters.chapter = event.target.value;
          persist();
          ensureSession(true);
        });
        els.topic.addEventListener("change", (event) => {
          state.filters.topic = event.target.value;
          persist();
          ensureSession(true);
        });
        els.difficulty.addEventListener("change", (event) => {
          state.filters.difficulty = event.target.value;
          persist();
          ensureSession(true);
        });
        els.type.addEventListener("change", (event) => {
          state.filters.type = event.target.value;
          persist();
          ensureSession(true);
        });
        els.size.addEventListener("change", (event) => {
          state.sessionSize = event.target.value;
          persist();
          ensureSession(true);
        });
        els.newSession.addEventListener("click", () => ensureSession(true));
        els.reset.addEventListener("click", () => {
          localStorage.removeItem(STORAGE_KEY);
          window.location.reload();
        });

        els.list.addEventListener("input", (event) => {
          const target = event.target;
          if (target.dataset.kind === "open" || target.dataset.kind === "fill") {
            state.answers[target.dataset.id] = target.value;
            persist();
            renderSummary(getSessionQuestions());
          }
        });

        els.list.addEventListener("change", (event) => {
          const target = event.target;
          if (target.dataset.kind === "choice") {
            evaluateChoice(target.dataset.id, target.value);
          }
        });

        els.list.addEventListener("click", (event) => {
          const button = event.target.closest("button");
          if (!button) {
            return;
          }
          const questionId = button.dataset.id;
          if (button.dataset.action === "toggle-reveal") {
            state.revealed[questionId] = !state.revealed[questionId];
            persist();
            render();
          }
          if (button.dataset.action === "mark") {
            setSelfMark(questionId, button.dataset.mark);
          }
          if (button.dataset.action === "check-fill") {
            evaluateFill(questionId);
          }
        });
      }

      wireEvents();
      ensureSession(false);
    })();
    """
)


def render_source_section(sources: list[dict[str, str]]) -> str:
    items = []
    for source in sources:
        pdf_link = f"../{source['pdf']}"
        items.append(
            f'<li><strong>{source["lecture"]}</strong> (<a href="{pdf_link}"><code>{source["pdf"]}</code></a>), '
            f'slides {source["slides"]}: {source["topics"]}</li>'
        )
    return (
        "<ul class=\"source-list\">\n"
        + "\n".join(items)
        + "\n</ul>\n"
        + "<div class=\"source-note\">Only lecture PDFs are used as content sources here. "
        "The sample exam is used only to choose emphasis and exam-answer style.</div>"
    )


def render_chapter_links(active_slug: str | None = None) -> str:
    links = []
    for idx, chapter in enumerate(CHAPTERS, start=1):
        active = " active" if chapter["slug"] == active_slug else ""
        links.append(
            f'<a class="nav-pill{active}" href="{chapter["slug"]}.html">{idx:02d}. {chapter["label"]}</a>'
        )
    return "\n".join(links)


def render_support_links(active_slug: str | None = None) -> str:
    links = []
    for page in SUPPORT_PAGES:
        active = " active" if page["slug"] == active_slug else ""
        links.append(f'<a class="nav-pill{active}" href="{page["slug"]}.html">{page["label"]}</a>')
    return "\n".join(links)


def render_top_nav(active_slug: str | None = None) -> str:
    index_active = " active" if active_slug == "index" else ""
    parts = [f'<a class="nav-pill{index_active}" href="index.html">Index</a>']
    parts.append(render_chapter_links(active_slug))
    parts.append(render_support_links(active_slug))
    return "\n".join(part for part in parts if part)


def render_chapter_ref_links(slugs: list[str]) -> str:
    links = []
    for slug in slugs:
        chapter = CHAPTER_LOOKUP[slug]
        links.append(
            f'<a class="nav-pill" href="{slug}.html">{chapter["label"]}</a>'
        )
    return '<div class="chapter-ref-links">' + "".join(links) + "</div>"


def render_string_list(items: list[str], class_name: str = "meta-list") -> str:
    return "<ul class=\"" + class_name + "\">\n" + "\n".join(
        f"<li>{render_rich_text(item)}</li>" for item in items
    ) + "\n</ul>"


def render_scope_badge(scope_flag: str) -> str:
    label, class_name = SCOPE_FLAG_META.get(scope_flag, ("Mixed Scope", "mixed"))
    return f'<span class="badge {class_name}">{label}</span>'


def render_exam_special_block(question_number: int) -> str:
    if question_number == 15:
        return compact(
            """
            <table class="comparison-table">
              <thead>
                <tr>
                  <th>Architecture</th>
                  <th>Feature</th>
                </tr>
              </thead>
              <tbody>
                <tr><td>AlexNet</td><td>Split computations across two GPUs</td></tr>
                <tr><td>ResNet</td><td>Shortcut connections</td></tr>
                <tr><td>GoogLeNet</td><td>Use 1x1 convolutions to reduce computations</td></tr>
                <tr><td>ZFNet</td><td>Use deconvnet to understand feature maps</td></tr>
                <tr><td>Xception</td><td>Decompose convolution into depth-only and spatial-only parts</td></tr>
              </tbody>
            </table>
            """
        )
    if question_number == 27:
        return compact(
            """
            <table class="comparison-table">
              <thead>
                <tr>
                  <th>Quantity</th>
                  <th>GD</th>
                  <th>SGD</th>
                </tr>
              </thead>
              <tbody>
                <tr><td>Convergence rate after \\(k\\) iterations</td><td>\\(1/k\\)</td><td>\\(1/\\sqrt{k}\\)</td></tr>
                <tr><td>Complexity per iteration</td><td>\\(O(nd)\\)</td><td>\\(O(d)\\)</td></tr>
                <tr><td>Iterations for precision \\(n^{-1/4}\\)</td><td>\\(n^{1/4}\\)</td><td>\\(n^{1/2}\\)</td></tr>
                <tr><td>Total complexity for precision \\(n^{-1/4}\\)</td><td>\\(n^{5/4} d\\)</td><td>\\(n^{1/2} d\\)</td></tr>
                <tr><td>Iterations for precision \\(n^{-3}\\)</td><td>\\(n^3\\)</td><td>\\(n^6\\)</td></tr>
                <tr><td>Total complexity for precision \\(n^{-3}\\)</td><td>\\(n^4 d\\)</td><td>\\(n^6 d\\)</td></tr>
              </tbody>
            </table>
            """
        )
    if question_number == 33:
        return compact(
            """
            <table class="comparison-table">
              <thead>
                <tr>
                  <th>Method</th>
                  <th>Main advantage in the stated regime</th>
                  <th>Main drawback in the stated regime</th>
                  <th>Correction ranking</th>
                </tr>
              </thead>
              <tbody>
                <tr><td>RMSprop</td><td>Adaptive stochastic steps fit large nonconvex deep-learning training.</td><td>Still heuristic and not a finite-sum variance-reduced method.</td><td>1</td></tr>
                <tr><td>SAGA</td><td>Variance reduction is useful on large finite sums.</td><td>Less natural when d is huge and the deep objective is nonconvex/nonsmooth.</td><td>2</td></tr>
                <tr><td>LBFGS</td><td>Useful curvature approximation on smaller smooth problems.</td><td>Memory and line-search style cost are poorly matched to the stated large-scale regime.</td><td>3</td></tr>
              </tbody>
            </table>
            """
        )
    return ""


def render_exam_recap_entry(entry: dict[str, object]) -> str:
    special_block = render_exam_special_block(int(entry["number"]))
    scope_note = ""
    if entry.get("scope_note"):
        scope_note = f'<div class="warning-box"><strong>Scope note.</strong> {render_rich_text(str(entry["scope_note"]))}</div>'
    return compact(
        f"""
        <article class="recap-entry" id="q{entry["number"]}">
          <div class="entry-head">
            <div>
              <p class="question-number">Question {entry["number"]} · {html.escape(str(entry["section"]))}</p>
              <h3>{render_rich_text(str(entry["question_text"]))}</h3>
            </div>
            <div class="badge-row">
              {render_scope_badge(str(entry["scope_flag"]))}
            </div>
          </div>
          <p><strong>Correction summary.</strong> {render_rich_text(str(entry["correction_summary"]))}</p>
          {special_block}
          <p><strong>What a full-credit answer needed.</strong></p>
          {render_string_list([str(item) for item in entry["full_credit"]], "answer-checklist")}
          <p><strong>Why this answer works.</strong> {render_rich_text(str(entry["explanation"]))}</p>
          <p><strong>Key concepts you must know first.</strong></p>
          {render_string_list([str(item) for item in entry["key_concepts"]], "answer-checklist")}
          <p><strong>Relevant revision chapters.</strong></p>
          {render_chapter_ref_links([str(item) for item in entry["linked_chapters"]])}
          <p><strong>Lecture references.</strong></p>
          {render_string_list([str(item) for item in entry["lecture_refs"]], "meta-list")}
          <p><strong>Correction references.</strong></p>
          {render_string_list([str(item) for item in entry["correction_refs"]], "meta-list")}
          <p><strong>Common traps.</strong></p>
          {render_string_list([str(item) for item in entry["common_traps"]], "answer-checklist")}
          {scope_note}
        </article>
        """
    )


def render_exam_recap_page() -> str:
    grouped_entries: dict[str, list[dict[str, object]]] = {"Deep Learning": [], "Optimization": []}
    for entry in EXAM_RECAP:
        grouped_entries[str(entry["section"])].append(entry)

    lecture_backed = sum(1 for entry in EXAM_RECAP if entry["scope_flag"] == "lecture-backed")
    mixed_scope = sum(1 for entry in EXAM_RECAP if entry["scope_flag"] == "mixed")
    correction_only = sum(1 for entry in EXAM_RECAP if entry["scope_flag"] == "correction-only")

    toc_links = []
    for entry in EXAM_RECAP:
        toc_links.append(f'<a class="nav-pill" href="#q{entry["number"]}">Q{entry["number"]}</a>')

    section_html = []
    for section_name, entries in grouped_entries.items():
        section_html.append(f'<section class="panel"><h2>{html.escape(section_name)} Questions</h2></section>')
        section_html.append('<div class="sections">')
        section_html.extend(render_exam_recap_entry(entry) for entry in entries)
        section_html.append("</div>")

    body = compact(
        f"""
        <div class="chapter-nav">
          <a class="nav-pill" href="index.html">&larr; Index</a>
          <a class="nav-pill" href="quiz-trainer.html">Go to Quiz Trainer &rarr;</a>
        </div>

        <section class="panel">
          <h2>How To Use This Page</h2>
          <p>This page follows the blank exam question by question, then distills the corrected exam into a cleaner revision format. Every answer is paraphrased, expanded with lecture-grounded explanation, and linked back to the relevant revision chapters.</p>
          <p>The scope badges matter. <strong>Lecture-backed</strong> means the corrected answer is well supported by the lecture PDFs. <strong>Mixed Scope</strong> means the correction and the lectures need to be reconciled carefully. <strong>Correction-only</strong> means the corrected exam mentions material that is not clearly developed in the lecture PDFs used for the main synthesis.</p>
        </section>

        <section class="panel">
          <h2>Recap At A Glance</h2>
          <div class="stats-grid">
            <div class="stat-card"><strong>{len(EXAM_RECAP)}</strong>Total corrected questions</div>
            <div class="stat-card"><strong>{lecture_backed}</strong>Lecture-backed items</div>
            <div class="stat-card"><strong>{mixed_scope}</strong>Mixed-scope items</div>
            <div class="stat-card"><strong>{correction_only}</strong>Correction-only items</div>
          </div>
          <div class="recap-toc">
            {"".join(toc_links)}
          </div>
        </section>

        {"".join(section_html)}

        <div class="chapter-nav">
          <a class="nav-pill" href="index.html">&larr; Index</a>
          <a class="nav-pill" href="quiz-trainer.html">Go to Quiz Trainer &rarr;</a>
        </div>
        """
    )
    return wrap_page(
        "MAP545 Exam Recap and Correction Guide",
        "Question-by-question corrected recap built from the local blank exam and corrected exam, with lecture-backed explanations and scope flags.",
        body,
        "exam-recap",
    )


def render_quiz_page() -> str:
    chapter_count = len({question["chapter"] for question in QUIZ_BANK})
    topic_count = len({question["topic"] for question in QUIZ_BANK})
    quiz_data = json.dumps(QUIZ_BANK, ensure_ascii=True).replace("</", "<\\/")
    body = compact(
        f"""
        <div class="chapter-nav">
          <a class="nav-pill" href="index.html">&larr; Index</a>
          <a class="nav-pill" href="exam-recap.html">Exam Recap</a>
        </div>

        <section class="panel">
          <h2>How This Trainer Works</h2>
          <p>This trainer mixes open-response prompts with automatically checked objective questions. Open-response questions are self-assessed with the built-in model answer and key-point checklist. Objective items are graded on the page.</p>
          <p>The question bank is lecture-backed and exam-shaped: the local exam PDFs guide the style and emphasis, but the content is generated from the lecture topics and revision chapters. Your answers and marks are stored locally in the browser so you can leave and come back.</p>
        </section>

        <section class="panel">
          <h2>Session Controls</h2>
          <div class="stats-grid">
            <div class="stat-card"><strong>{len(QUIZ_BANK)}</strong>Total generated questions</div>
            <div class="stat-card"><strong>{chapter_count}</strong>Covered chapter pages</div>
            <div class="stat-card"><strong>{topic_count}</strong>Distinct quiz topics</div>
          </div>
          <div class="quiz-toolbar">
            <div class="field">
              <label for="filter-chapter">Chapter</label>
              <select id="filter-chapter"></select>
            </div>
            <div class="field">
              <label for="filter-topic">Topic</label>
              <select id="filter-topic"></select>
            </div>
            <div class="field">
              <label for="filter-difficulty">Difficulty</label>
              <select id="filter-difficulty"></select>
            </div>
            <div class="field">
              <label for="filter-type">Question Type</label>
              <select id="filter-type"></select>
            </div>
            <div class="field">
              <label for="session-size">Session Size</label>
              <select id="session-size">
                <option value="10">10</option>
                <option value="20">20</option>
                <option value="50">50</option>
                <option value="All">All</option>
              </select>
            </div>
          </div>
          <div class="quiz-actions">
            <button class="button primary" id="new-session" type="button">Generate New Session</button>
            <button class="button" id="reset-progress" type="button">Reset Session And Local Progress</button>
          </div>
          <p class="small-note">Open-response items are meant to be answered like exam questions: in phrases, with the key equation or distinction when relevant. Use the reveal button to compare your answer against the expected checklist.</p>
        </section>

        <section class="panel">
          <h2>Progress Summary</h2>
          <div class="stats-grid" id="quiz-summary"></div>
        </section>

        <section class="panel">
          <h2>Current Session</h2>
          <div class="question-list" id="quiz-list"></div>
        </section>

        <script id="quiz-bank-data" type="application/json">{quiz_data}</script>
        <script defer src="quiz-trainer.js"></script>
        """
    )
    return wrap_page(
        "MAP545 Interactive Quiz Trainer",
        "Large lecture-backed exam-style practice bank with on-page answering, auto-checking for objective items, and self-marking for open responses.",
        body,
        "quiz-trainer",
    )


def wrap_page(
    title: str,
    subtitle: str,
    body: str,
    active_slug: str | None = None,
) -> str:
    body = convert_formula_blocks(body)
    return compact(
        f"""
        <!doctype html>
        <html lang="en">
        <head>
          <meta charset="utf-8">
          <meta name="viewport" content="width=device-width, initial-scale=1">
          <title>{title}</title>
          <link rel="stylesheet" href="styles.css">
          <script>
            window.MathJax = {{
              tex: {{
                inlineMath: [['\\\\(', '\\\\)']],
                displayMath: [['\\\\[', '\\\\]']]
              }},
              options: {{
                skipHtmlTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code']
              }}
            }};
          </script>
          <script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>
        </head>
        <body>
          <main class="page">
            <header class="hero">
              <p class="eyebrow">MAP545 Revision Site</p>
              <h1>{title}</h1>
              <p class="subtitle">{subtitle}</p>
              <nav class="top-nav">
                {render_top_nav(active_slug)}
              </nav>
            </header>
            {body}
            <footer>
              Built locally from the PDFs in this folder. Lecture chapters use the lecture PDFs as their content source. The exam recap and quiz pages use the local exam PDFs for question wording, correction guidance, and emphasis, with non-lecture-backed material explicitly flagged.
            </footer>
          </main>
        </body>
        </html>
        """
    )


def render_chapter_page(index: int, chapter: dict[str, object]) -> str:
    prev_link = "index.html" if index == 0 else f'{CHAPTERS[index - 1]["slug"]}.html'
    prev_label = "Index" if index == 0 else CHAPTERS[index - 1]["label"]
    next_link = "index.html" if index == len(CHAPTERS) - 1 else f'{CHAPTERS[index + 1]["slug"]}.html'
    next_label = "Index" if index == len(CHAPTERS) - 1 else CHAPTERS[index + 1]["label"]
    body = compact(
        f"""
        <div class="chapter-nav">
          <a class="nav-pill" href="{prev_link}">&larr; {prev_label}</a>
          <a class="nav-pill" href="index.html">Back to Index</a>
          <a class="nav-pill" href="{next_link}">{next_label} &rarr;</a>
        </div>
        <div class="sections">
          <section class="panel">
            <h2>Chapter Overview</h2>
            {chapter["overview"]}
          </section>
          <section class="panel">
            <h2>Important Definitions</h2>
            {chapter["definitions"]}
          </section>
          <section class="panel">
            <h2>Key Concepts and Intuition</h2>
            {chapter["key_concepts"]}
          </section>
          <section class="panel">
            <h2>Mathematical Content</h2>
            {chapter["math"]}
          </section>
          <section class="panel">
            <h2>Distinctions and Comparisons</h2>
            {chapter["distinctions"]}
          </section>
          <section class="panel">
            <h2>Exam-Oriented Understanding</h2>
            {chapter["exam_understanding"]}
          </section>
          <section class="panel">
            <h2>Source References</h2>
            {render_source_section(chapter["sources"])}
          </section>
          <section class="panel">
            <h2>Relevant Exam Alignment</h2>
            {chapter["exam_alignment"]}
          </section>
        </div>
        <div class="chapter-nav">
          <a class="nav-pill" href="{prev_link}">&larr; {prev_label}</a>
          <a class="nav-pill" href="index.html">Back to Index</a>
          <a class="nav-pill" href="{next_link}">{next_label} &rarr;</a>
        </div>
        """
    )
    return wrap_page(chapter["title"], chapter["label"], body, str(chapter["slug"]))


def render_index_page() -> str:
    chapter_cards = []
    for idx, chapter in enumerate(CHAPTERS, start=1):
        chapter_cards.append(
            compact(
                f"""
                <a class="chapter-link" href="{chapter["slug"]}.html">
                  <div class="chapter-number">Chapter {idx:02d}</div>
                  <h3>{chapter["title"]}</h3>
                  <p>{chapter["label"]}. Chronological position in the course: {idx} / {len(CHAPTERS)}.</p>
                </a>
                """
            )
        )

    tool_cards = [
        compact(
            """
            <a class="tool-link" href="exam-recap.html">
              <div class="chapter-number">Exam Tool</div>
              <h3>Exam Recap</h3>
              <p>Question-by-question corrected exam walkthrough with lecture links, scope flags, and cleaned explanations for every item.</p>
            </a>
            """
        ),
        compact(
            """
            <a class="tool-link" href="quiz-trainer.html">
              <div class="chapter-number">Practice Tool</div>
              <h3>Quiz Trainer</h3>
              <p>Interactive lecture-backed practice bank with open-response prompts, auto-checked objective items, and local browser persistence.</p>
            </a>
            """
        ),
    ]

    body = compact(
        f"""
        <section class="panel">
          <h2>Purpose</h2>
          <p>This mini-site is an exam-oriented revision synthesis for MAP545, built only from the seven lecture PDFs in the folder for course content. It is deliberately longer and more explicit than the slides: definitions are unpacked, formulas are named, algorithms are contextualized, and the local exam PDFs are used to drive the recap and the practice tooling.</p>
        </section>

        <section class="panel">
          <h2>How This Synthesis Is Organized</h2>
          <ul class="toc">
            <li>The navigation follows lecture chronology, not topic clustering by discipline.</li>
            <li>Each chapter page follows the same template: overview, definitions, intuition, mathematical content, comparisons, exam-oriented understanding, source references, and exam alignment.</li>
            <li>When optimization material overlaps across lectures, the fullest explanation is kept at the earliest natural chapter and later chapters focus on extensions or wrap-up insights.</li>
            <li>The exam recap page uses the local blank exam and corrected exam as exam-specific sources, but it explicitly flags any corrected item that is not clearly supported by the lecture PDFs.</li>
            <li>The quiz trainer is lecture-backed and exam-shaped: the lectures provide the content, while the exam PDFs guide emphasis and answer style.</li>
          </ul>
        </section>

        <section class="panel">
          <h2>Course Structure Summary</h2>
          <div class="grid">
            <div class="card">
              <h3>Optimization Track</h3>
              <p>Foundations and geometry of optimization, GD and SGD, then extensions: acceleration, variance reduction, Newton-type methods, coordinate methods, adaptivity, and practical deep-learning optimizers.</p>
            </div>
            <div class="card">
              <h3>Deep Learning Track</h3>
              <p>Supervised learning and neural-network basics, training ingredients and regularization, then specialized architectures: CNNs for images and RNNs/embeddings for sequences.</p>
            </div>
            <div class="card">
              <h3>Shared Thread</h3>
              <p>Backpropagation supplies gradients; optimization determines how these gradients are used. The course repeatedly links architecture design to optimizer behavior, conditioning, and generalization.</p>
            </div>
          </div>
        </section>

        <section class="panel">
          <h2>Table of Contents</h2>
          <div class="chapter-links">
            {"".join(chapter_cards)}
          </div>
        </section>

        <section class="panel">
          <h2>Exam Tools</h2>
          <div class="tool-links">
            {"".join(tool_cards)}
          </div>
        </section>

        <section class="panel">
          <h2>Source Policy</h2>
          <p>Course content source PDFs: <a href="../APM52445_Optimization_2026_Lect1_annot.pdf"><code>APM52445_Optimization_2026_Lect1_annot.pdf</code></a>, <a href="../APM52445-Optimization-Lect2.pdf"><code>APM52445-Optimization-Lect2.pdf</code></a>, <a href="../APM52445-Optimization-Lect3.pdf"><code>APM52445-Optimization-Lect3.pdf</code></a>, <a href="../2026_DL_1.pdf"><code>2026_DL_1.pdf</code></a>, <a href="../2026_DL_2.pdf"><code>2026_DL_2.pdf</code></a>, <a href="../2026_DL_3.pdf"><code>2026_DL_3.pdf</code></a>, and <a href="../2026_DL_4.pdf"><code>2026_DL_4.pdf</code></a>.</p>
          <p>Exam PDFs: <a href="../Exam_Map545.pdf"><code>Exam_Map545.pdf</code></a> for original wording and <a href="../Final Optimization.pdf"><code>Final Optimization.pdf</code></a> for correction guidance. These are used on the exam recap page and to shape the quiz trainer, not to silently rewrite lecture-backed course content.</p>
        </section>

        <section class="panel">
          <h2>EXAM MUST KNOW</h2>

          <h3>1. Definitions to know by heart</h3>
          <ul class="must-know-list">
            <li>Risk, loss, Bayes predictor, validation/test split, empirical risk minimization.</li>
            <li>Neuron, perceptron, logistic regression, softmax, backpropagation.</li>
            <li>Convexity, <code>L</code>-smoothness, <code>&mu;</code>-strong convexity, condition number.</li>
            <li>Convolution, pooling, weight sharing, feature map, flatten layer.</li>
            <li>RNN hidden state, BPTT, TBPTT, LSTM, GRU, embedding.</li>
          </ul>

          <h3>2. Key formulas / update rules / identities to know</h3>
          <div class="formula"><code>Perceptron update: w~ &larr; w~ + y<sub>i</sub>x~<sub>i</sub> when y<sub>i</sub>&lt;w~, x~<sub>i</sub>&gt; &le; 0</code></div>
          <div class="formula"><code>GD: &theta;<sub>t+1</sub> = &theta;<sub>t</sub> - &eta;&nabla;f(&theta;<sub>t</sub>)</code></div>
          <div class="formula"><code>SGD: &theta;<sub>t</sub> = &theta;<sub>t-1</sub> - &eta;<sub>t</sub>g<sub>t</sub>(&theta;<sub>t-1</sub>)</code></div>
          <div class="formula"><code>Backprop: &delta;<sup>(k)</sup> = (W<sup>(k+1)</sup>)<sup>T</sup>&delta;<sup>(k+1)</sup> &odot; &sigma;'(z<sup>(k)</sup>)</code></div>
          <div class="formula"><code>Softmax: P(Y=i | X=x) = exp(z<sub>i</sub>) / &sum;<sub>k</sub> exp(z<sub>k</sub>)</code></div>
          <div class="formula"><code>Newton: &theta;<sub>t+1</sub> = &theta;<sub>t</sub> - (&nabla;<sup>2</sup>f(&theta;<sub>t</sub>))<sup>-1</sup>&nabla;f(&theta;<sub>t</sub>)</code></div>
          <div class="formula"><code>Heavy Ball: &theta;<sub>t+1</sub> = &theta;<sub>t</sub> - &eta;<sub>t</sub>&nabla;f(&theta;<sub>t</sub>) + &beta;<sub>t</sub>(&theta;<sub>t</sub> - &theta;<sub>t-1</sub>)</code></div>
          <div class="formula"><code>RNN: h<sub>t</sub> = tanh(W<sub>HH</sub>h<sub>t-1</sub> + W<sub>IH</sub>x<sub>t</sub> + b<sub>h</sub>)</code></div>
          <div class="formula"><code>LSTM memory path: c<sub>t</sub> = f<sub>t</sub> &odot; c<sub>t-1</sub> + i<sub>t</sub> &odot; g<sub>t</sub></code></div>

          <h3>3. Core concepts most likely to be tested</h3>
          <ul class="must-know-list">
            <li>Why backpropagation is computationally efficient and why it is not an optimization algorithm.</li>
            <li>Why CNNs fit images better than dense MLPs.</li>
            <li>Why ReLU is usually preferred to sigmoid/tanh in hidden layers, and what dead neurons are.</li>
            <li>What conditioning means geometrically and why momentum / Newton-type methods help.</li>
            <li>Why SGD is favored in ML despite weaker asymptotic accuracy than GD.</li>
            <li>Why gated RNNs help with long-range dependencies.</li>
          </ul>

          <h3>4. Typical exam reasoning patterns</h3>
          <ul class="must-know-list">
            <li>Define the object, then give the equation, then give the interpretation.</li>
            <li>Compare two nearby concepts by naming the exact difference in trainable parameters, computational cost, or gradient behavior.</li>
            <li>State assumptions before stating convergence rates.</li>
            <li>For architecture questions, tie the choice to the data structure: image, sequence, regression, or classification.</li>
            <li>For optimizer questions, mention both the advantage and the drawback.</li>
          </ul>

          <h3>5. Common traps and confusions</h3>
          <ul class="must-know-list">
            <li>Backpropagation is not GD, SGD, Adam, or any optimizer. It is a gradient-computation procedure.</li>
            <li>Perceptron algorithm is not a training method for deep networks.</li>
            <li>0-1 loss is not a practical gradient-based training loss.</li>
            <li>Pooling and flatten layers do not introduce trainable parameters.</li>
            <li>In RNNs, vanishing gradient refers especially to early-time contributions becoming negligible.</li>
            <li>Output-layer choice depends on the prediction target; there is no one-size-fits-all last layer.</li>
          </ul>

          <h3>6. Minimum knowledge to pass</h3>
          <ul class="must-know-list">
            <li><strong>Chapter 1.</strong> Definitions of convexity/smoothness/strong convexity, GD and SGD updates, and the practical GD versus SGD tradeoff.</li>
            <li><strong>Chapter 2.</strong> Supervised learning setup, neuron operation, perceptron update, logistic regression idea, and what backpropagation does.</li>
            <li><strong>Chapter 3.</strong> Heavy Ball versus NAG, basic idea of variance reduction, and Newton update.</li>
            <li><strong>Chapter 4.</strong> ReLU versus sigmoid/tanh, task-compatible output units, at least four regularization techniques, and dropout train/test distinction.</li>
            <li><strong>Chapter 5.</strong> Convolution versus pooling, why CNNs suit images, and the main signatures of AlexNet / GoogLeNet / ResNet.</li>
            <li><strong>Chapter 6.</strong> Standard RNN recurrence, vanishing gradient in the recurrent setting, and TBPTT.</li>
            <li><strong>Chapter 7.</strong> Coordinate/adaptive method intuition and the difference between Adagrad, RMSprop, and Adam.</li>
          </ul>

          <h3>7. Recurring themes suggested by the example exam</h3>
          <ul class="must-know-list">
            <li>The exam rewards phrase-based explanations, not bare formulas.</li>
            <li>Definitions, update equations, and "why this method / layer / activation?" questions are central.</li>
            <li>Comparison questions are common: GD versus SGD, convolution versus pooling, RNN versus LSTM/GRU, SAG versus SVRG.</li>
            <li>Common zero-point mistakes are explicitly hinted by the exam: confusing backpropagation with optimization, ignoring train/test differences in dropout, or omitting assumptions behind rates.</li>
          </ul>
        </section>
        """
    )
    return wrap_page(
        "MAP545 Revision Synthesis",
        "A navigable revision website built only from the local lecture PDFs, with exam emphasis guided by the sample final.",
        body,
        "index",
    )


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "styles.css").write_text(CSS, encoding="utf-8")
    (ROOT / "quiz-trainer.js").write_text(QUIZ_SCRIPT, encoding="utf-8")
    (ROOT / ".source-map.json").write_text(
        json.dumps(SOURCE_MAP, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    (ROOT / ".pdf-extract.json").write_text(
        json.dumps(extract_pdf_cache(), indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )
    (ROOT / "index.html").write_text(render_index_page(), encoding="utf-8")
    (ROOT / "exam-recap.html").write_text(render_exam_recap_page(), encoding="utf-8")
    (ROOT / "quiz-trainer.html").write_text(render_quiz_page(), encoding="utf-8")
    for idx, chapter in enumerate(CHAPTERS):
        path = ROOT / f'{chapter["slug"]}.html'
        path.write_text(render_chapter_page(idx, chapter), encoding="utf-8")


if __name__ == "__main__":
    main()
