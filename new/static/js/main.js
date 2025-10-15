// Resto 2.0 - Enhanced Main JavaScript
// Beautiful restaurant experience with modern functionality

document.addEventListener('DOMContentLoaded', function() {
    // Initialize all enhanced components
    initializeAnimations();
    initializeCart();
    initializeSearch();
    initializeReviews();
    initializeScrollEffects();
    initializeTooltips();
    initializeEnhancedUI();
    
    console.log('🍽️ Resto 2.0 - Enhanced UI loaded successfully!');
});

// Enhanced UI Initialization
function initializeEnhancedUI() {
    // Auto-hide alerts after 5 seconds
    setTimeout(function() {
        var alerts = document.querySelectorAll('.alert');
        alerts.forEach(function(alert) {
            var alertInstance = new bootstrap.Alert(alert);
            alertInstance.close();
        });
    }, 5000);
    
    // Add loading animations to buttons
    document.querySelectorAll('.btn').forEach(btn => {
        btn.addEventListener('click', function() {
            if (!this.classList.contains('no-loading')) {
                this.classList.add('btn-loading');
                setTimeout(() => this.classList.remove('btn-loading'), 2000);
            }
        });
    });
    
    // Smooth scrolling for anchor links
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
            e.preventDefault();
            const target = document.querySelector(this.getAttribute('href'));
            if (target) {
                target.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            }
        });
    });
// Utility functions
function showLoader() {
    const loader = document.createElement('div');
    loader.className = 'loading-overlay';
    loader.id = 'loader';
    loader.innerHTML = `
        <div class="loading-spinner">
            <div class="spinner-border text-warning" role="status">
                <span class="visually-hidden">Loading...</span>
            </div>
            <p class="text-warning mt-3">Please wait...</p>
        </div>
    `;
    document.body.appendChild(loader);
}

function hideLoader() {
    const loader = document.getElementById('loader');
    if (loader) {
        loader.style.opacity = '0';
        setTimeout(() => loader.remove(), 300);
    }
}

function showAlert(message, type = 'info') {
    const alertContainer = document.createElement('div');
    alertContainer.className = `alert alert-${type} alert-dismissible fade show modern-alert`;
    alertContainer.setAttribute('role', 'alert');
    alertContainer.innerHTML = `
        <i class="fas fa-${type === 'success' ? 'check-circle' : type === 'danger' ? 'exclamation-triangle' : 'info-circle'} me-2"></i>
        ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    const container = document.querySelector('main .container') || document.querySelector('.container-fluid');
    container.insertBefore(alertContainer, container.firstChild);
    
    // Auto-hide after 5 seconds
    setTimeout(() => {
        const alert = new bootstrap.Alert(alertContainer);
        alert.close();
    }, 5000);
}

// Cart Management
let cart = JSON.parse(localStorage.getItem('cart')) || [];

function initializeCart() {
    updateCartDisplay();
    
    // Add to cart functionality
    document.addEventListener('click', function(e) {
        if (e.target.classList.contains('add-to-cart')) {
            e.preventDefault();
            const itemId = e.target.dataset.itemId;
            const itemName = e.target.dataset.itemName;
            const itemPrice = parseFloat(e.target.dataset.itemPrice);
            
            addToCart(itemId, itemName, itemPrice);
            showCartNotification(itemName);
        }
    });
}

function addToCart(id, name, price, customizations = {}) {
    const existingItem = cart.find(item => item.id === id);
    
    if (existingItem) {
        existingItem.quantity += 1;
    } else {
        cart.push({
            id: id,
            name: name,
            price: price,
            quantity: 1,
            customizations: customizations
        });
    }
    
    localStorage.setItem('cart', JSON.stringify(cart));
    updateCartDisplay();
}

function updateCartDisplay() {
    const cartCount = document.querySelector('.cart-count');
    const totalItems = cart.reduce((sum, item) => sum + item.quantity, 0);
    
    if (cartCount) {
        cartCount.textContent = totalItems;
        cartCount.style.display = totalItems > 0 ? 'inline' : 'none';
    }
}

function showCartNotification(itemName) {
    const notification = document.createElement('div');
    notification.className = 'cart-notification';
    notification.innerHTML = `
        <i class="fas fa-check-circle"></i>
        <span>${itemName} added to cart!</span>
    `;
    
    document.body.appendChild(notification);
    
    setTimeout(() => notification.classList.add('show'), 100);
    setTimeout(() => {
        notification.classList.remove('show');
        setTimeout(() => document.body.removeChild(notification), 300);
    }, 3000);
}

// Search Functionality
function initializeSearch() {
    const searchInput = document.querySelector('#menu-search');
    const categoryFilter = document.querySelector('#category-filter');
    
    if (searchInput) {
        searchInput.addEventListener('input', debounce(filterMenu, 300));
    }
    
    if (categoryFilter) {
        categoryFilter.addEventListener('change', filterMenu);
    }
}

function filterMenu() {
    const searchTerm = document.querySelector('#menu-search')?.value.toLowerCase() || '';
    const categoryFilter = document.querySelector('#category-filter')?.value || '';
    
    const menuItems = document.querySelectorAll('.menu-item');
    
    menuItems.forEach(item => {
        const name = item.dataset.name?.toLowerCase() || '';
        const category = item.dataset.category?.toLowerCase() || '';
        
        let show = true;
        
        if (searchTerm && !name.includes(searchTerm)) {
            show = false;
        }
        
        if (categoryFilter && category !== categoryFilter) {
            show = false;
        }
        
        if (show) {
            item.style.display = 'block';
            setTimeout(() => item.classList.add('fade-in'), 10);
        } else {
            item.classList.remove('fade-in');
            setTimeout(() => item.style.display = 'none', 300);
        }
    });
}

// Reviews Functionality
function initializeReviews() {
    const starRatings = document.querySelectorAll('.star-rating');
    
    starRatings.forEach(rating => {
        const stars = rating.querySelectorAll('.star');
        
        stars.forEach((star, index) => {
            star.addEventListener('mouseenter', () => {
                highlightStars(stars, index + 1);
            });
            
            star.addEventListener('click', () => {
                setRating(rating, index + 1);
            });
        });
        
        rating.addEventListener('mouseleave', () => {
            const currentRating = rating.dataset.rating || 0;
            highlightStars(stars, currentRating);
        });
    });
}

function highlightStars(stars, count) {
    stars.forEach((star, index) => {
        star.classList.toggle('active', index < count);
    });
}

function setRating(ratingElement, value) {
    ratingElement.dataset.rating = value;
    const hiddenInput = ratingElement.parentElement.querySelector('input[type="hidden"]');
    if (hiddenInput) {
        hiddenInput.value = value;
    }
}

// Scroll Effects
function initializeScrollEffects() {
    const navbar = document.querySelector('.navbar');
    let lastScroll = 0;
    
    window.addEventListener('scroll', () => {
        const currentScroll = window.pageYOffset;
        
        if (currentScroll > 100) {
            navbar.classList.add('scrolled');
        } else {
            navbar.classList.remove('scrolled');
        }
        
        if (currentScroll > lastScroll && currentScroll > 200) {
            navbar.style.transform = 'translateY(-100%)';
        } else {
            navbar.style.transform = 'translateY(0)';
        }
        
        lastScroll = currentScroll;
    });
}

// Animations
function initializeAnimations() {
    const observerOptions = {
        threshold: 0.1,
        rootMargin: '0px 0px -50px 0px'
    };
    
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('animate-in');
            }
        });
    }, observerOptions);
    
    document.querySelectorAll('.animate-on-scroll').forEach(el => {
        observer.observe(el);
    });
}

// QR Code functionality - handled in qr_generator.html template
// function generateQR() and downloadQR() are defined in the QR generator template

// Utility Functions
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// API helper functions
async function apiRequest(url, options = {}) {
    showLoader();
    try {
        const response = await fetch(url, {
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            },
            ...options
        });
        
        const data = await response.json();
        hideLoader();
        
        if (!response.ok) {
            throw new Error(data.message || 'API request failed');
        }
        
        return data;
    } catch (error) {
        hideLoader();
        console.error('API Error:', error);
        showAlert(error.message, 'danger');
        throw error;
    }
}
    try {
        const response = await fetch(url, {
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            },
            ...options
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        return data;
    } catch (error) {
        console.error('API request failed:', error);
        showAlert('An error occurred. Please try again.', 'danger');
        throw error;
    } finally {
        hideLoader();
    }
}

// Format currency
function formatCurrency(amount) {
    return `₹${amount.toFixed(2)}`;
}

// Format date
function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-IN', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    });
}
